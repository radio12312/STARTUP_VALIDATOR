"""Base Agent Class with A2A, MCP, and Audit Integration.

Abstract base class that all agents inherit from. Provides:
- A2A client for inter-agent communication
- MCP client for external tool access
- Audit manager for output verification
- Model router for LLM access
- State manager for context persistence
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, AsyncGenerator
from uuid import uuid4
import asyncio
import logging

from models.router import ModelRouter, TaskType, CompletionRequest
from models.schemas import ProviderName
from state.manager import StateManager
from state.schemas import SessionManifest, AgentRecord, TaskRecord, AgentRole, TaskStatus
from tools.mcp_client import AgentMCPClient, ServerConfig, DEFAULT_SERVERS
from a2a.client import A2AClient, MultiAgentClient
from a2a.protocol import Message, create_user_message, create_text_part, create_data_part
from audit.manager import AuditManager, AuditConfig, AuditResult, AuditStatus

logger = logging.getLogger(__name__)


@dataclass
class AgentConfig:
    """Configuration for an agent."""
    role: AgentRole
    name: str
    system_prompt: str
    model: Optional[str] = None
    provider: Optional[ProviderName] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    task_type: TaskType = TaskType.REASONING
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentContext:
    """Runtime context for an agent execution."""
    session_id: str
    agent_id: str
    task_id: Optional[str] = None
    parent_task_id: Optional[str] = None
    input_data: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    """Abstract base class for all agents in the system.
    
    Provides common infrastructure:
    - A2A communication with other agents
    - MCP tool access (web search, calculator, file ops, vector DB)
    - Audit framework integration
    - Model routing with fallback
    - State management for context persistence
    """
    
    def __init__(
        self,
        config: AgentConfig,
        state_manager: StateManager,
        model_router: ModelRouter,
        audit_manager: AuditManager,
        mcp_client: Optional[AgentMCPClient] = None,
        a2a_client: Optional[A2AClient] = None,
        multi_agent_client: Optional[MultiAgentClient] = None,
    ):
        self.config = config
        self.state_manager = state_manager
        self.model_router = model_router
        self.audit_manager = audit_manager
        self.mcp_client = mcp_client
        self.a2a_client = a2a_client
        self.multi_agent_client = multi_agent_client
        
        # Runtime state
        self._session_id: Optional[str] = None
        self._agent_id: Optional[str] = None
        self._current_task: Optional[TaskRecord] = None
        self._agent_record: Optional[AgentRecord] = None
        
    # ==================== Abstract Methods ====================
    
    @abstractmethod
    async def execute(self, context: AgentContext) -> Dict[str, Any]:
        """Execute the agent's main logic.
        
        Args:
            context: Execution context with session, task, and input data
            
        Returns:
            Dictionary with agent output and any artifacts
        """
        pass
    
    @abstractmethod
    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate the agent's output through audit pipeline.
        
        Args:
            output: The agent's output to validate
            
        Returns:
            AuditResult with verification, confidence, and hallucination checks
        """
        pass
    
    # ==================== Lifecycle Methods ====================
    
    async def initialize(self, session_id: str, task_id: Optional[str] = None) -> None:
        """Initialize agent for a session/task."""
        self._session_id = session_id
        
        # Create agent record in state manager
        self._agent_record = self.state_manager.create_agent(
            session_id=session_id,
            role=self.config.role,
            name=self.config.name,
            model=self.config.model or "auto",
            provider=self.config.provider.value if self.config.provider else "auto",
            system_prompt=self.config.system_prompt,
            metadata=self.config.metadata
        )
        self._agent_id = self._agent_record.agent_id
        
        # Initialize A2A client if not provided
        if self.a2a_client is None and self.multi_agent_client is not None:
            # Will be set up by supervisor
            pass
            
        logger.info(f"Initialized agent {self.config.name} ({self._agent_id}) in session {session_id}")
    
    async def run(self, context: AgentContext) -> Dict[str, Any]:
        """Run the agent with full lifecycle management."""
        # Set up context
        await self.initialize(context.session_id, context.task_id)
        
        # Create task record
        self._current_task = self.state_manager.create_task(
            session_id=context.session_id,
            name=self.config.name,
            description=f"{self.config.role.value} task",
            agent_id=self._agent_id,
            task_type=self.config.task_type.value,
            input_data=context.input_data,
            metadata=context.metadata
        )
        
        task_id = self._current_task.task_id
        self.state_manager.start_task(context.session_id, task_id)
        self.state_manager.start_agent(context.session_id, self._agent_id)
        
        try:
            # Execute main logic
            output = await self.execute(context)
            
            # Save context for future retrieval
            self._save_context(output)
            
            # Validate output
            audit_result = await self.validate_output(output)
            
            # Complete task with results
            self.state_manager.complete_task(
                session_id=context.session_id,
                task_id=task_id,
                output_data=output,
                tokens_used=self._get_tokens_used(),
                cost_usd=self._get_cost_usd()
            )
            
            self.state_manager.complete_agent(context.session_id, self._agent_id)
            
            return {
                "output": output,
                "audit": audit_result,
                "task_id": task_id,
                "agent_id": self._agent_id
            }
            
        except Exception as e:
            logger.error(f"Agent {self.config.name} failed: {e}")
            self.state_manager.fail_task(context.session_id, task_id, str(e))
            raise
    
    # ==================== Model Completion ====================
    
    async def complete(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        task_type: Optional[TaskType] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> str:
        """Complete a prompt using the model router with audit tracking."""
        request = CompletionRequest(
            prompt=prompt,
            system_prompt=system_prompt or self.config.system_prompt,
            task_type=task_type or self.config.task_type,
            temperature=temperature if temperature is not None else self.config.temperature,
            max_tokens=max_tokens or self.config.max_tokens,
            extra_params=kwargs
        )
        
        response = await self.model_router.complete(request)
        
        # Log token usage
        if response.usage:
            self.state_manager.log_token_usage(
                model=response.model,
                provider=response.provider.value,
                operation="completion",
                prompt_tokens=response.usage.get("prompt_tokens", 0),
                completion_tokens=response.usage.get("completion_tokens", 0),
                total_tokens=response.usage.get("total_tokens", 0),
                cost_usd=response.usage.get("cost_usd", 0.0),
                session_id=self._session_id,
                agent_id=self._agent_id
            )
        
        return response.content
    
    async def complete_with_structured_output(
        self,
        prompt: str,
        schema: Dict[str, Any],
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Complete with structured output parsing (uses MCP calculator for JSON parsing)."""
        structured_prompt = f"""{prompt}

Respond with valid JSON matching this schema:
{schema}

Only output the JSON, no additional text."""
        
        response_text = await self.complete(structured_prompt, system_prompt, **kwargs)
        
        import json
        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            # Try to extract JSON from response
            import re
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            raise ValueError(f"Failed to parse structured output: {response_text[:200]}")
    
    # ==================== MCP Tool Access ====================
    
    async def web_search(self, query: str, num_results: int = 10) -> List[Dict[str, Any]]:
        """Search the web via MCP."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.web_search(query, num_results)
    
    async def web_fetch(self, url: str) -> Dict[str, Any]:
        """Fetch and extract content from a URL via MCP."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.web_fetch(url)
    
    async def calculate(self, expression: str) -> Dict[str, Any]:
        """Calculate expression via MCP calculator."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.calculate(expression)
    
    async def financial_model(self, **kwargs) -> Dict[str, Any]:
        """Build financial model via MCP calculator."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.financial_model(**kwargs)
    
    async def unit_economics(self, **kwargs) -> Dict[str, Any]:
        """Calculate unit economics via MCP calculator."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.unit_economics(**kwargs)
    
    async def npv(self, **kwargs) -> Dict[str, Any]:
        """Calculate NPV via MCP calculator."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.npv(**kwargs)
    
    async def irr(self, **kwargs) -> Dict[str, Any]:
        """Calculate IRR via MCP calculator."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.irr(**kwargs)
    
    async def breakeven(self, **kwargs) -> Dict[str, Any]:
        """Calculate breakeven via MCP calculator."""
        if not self.mcp_client:
            raise RuntimeError("MCP client not configured")
        return await self.mcp_client.breakeven(**kwargs)
    
    # ==================== A2A Communication ====================
    
    async def send_to_agent(
        self,
        agent_type: str,
        message: str,
        data: Optional[Dict[str, Any]] = None
    ) -> Any:
        """Send a message to another agent via A2A."""
        if not self.multi_agent_client:
            raise RuntimeError("Multi-agent client not configured")
        
        client = await self.multi_agent_client.get_client(agent_type)
        
        if data:
            msg = create_user_message(parts=[create_data_part(data)])
        else:
            msg = create_user_message(parts=[create_text_part(message)])
        
        return await client.send_task(msg)
    
    async def stream_to_agent(
        self,
        agent_type: str,
        message: str,
        data: Optional[Dict[str, Any]] = None
    ) -> AsyncGenerator[Any, None]:
        """Stream messages to/from another agent via A2A."""
        if not self.multi_agent_client:
            raise RuntimeError("Multi-agent client not configured")
        
        client = await self.multi_agent_client.get_client(agent_type)
        
        if data:
            msg = create_user_message(parts=[create_data_part(data)])
        else:
            msg = create_user_message(parts=[create_text_part(message)])
        
        async for task in client.stream_task(msg):
            yield task
    
    # ==================== State Management ====================
    
    def _save_context(self, output: Dict[str, Any]) -> None:
        """Save agent context to state manager."""
        if self._session_id and self._agent_id:
            import json
            context = json.dumps(output, indent=2, default=str)
            self.state_manager.save_context(
                session_id=self._session_id,
                agent_id=self._agent_id,
                context=context,
                context_type="output"
            )
    
    def save_research_finding(
        self,
        finding: str,
        source: str,
        topic: str,
        confidence: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save a research finding to the knowledge base."""
        if self._session_id and self._agent_id:
            return self.state_manager.save_research_finding(
                session_id=self._session_id,
                agent_id=self._agent_id,
                finding=finding,
                source=source,
                topic=topic,
                confidence=confidence,
                metadata=metadata
            )
        return ""
    
    def load_context(self, context_type: str = "output") -> Optional[str]:
        """Load agent context from state manager."""
        if self._session_id and self._agent_id:
            return self.state_manager.load_context(
                session_id=self._session_id,
                agent_id=self._agent_id,
                context_type=context_type
            )
        return None
    
    # ==================== Audit Integration ====================
    
    async def audit_output(
        self,
        prompt: str,
        output: str,
        task_id: Optional[str] = None,
        config: Optional[AuditConfig] = None
    ) -> AuditResult:
        """Run audit on agent output."""
        return await self.audit_manager.audit_agent_output(
            session_id=self._session_id or "",
            agent_id=self._agent_id or self.config.name,
            task_id=task_id or (self._current_task.task_id if self._current_task else None),
            original_prompt=prompt,
            agent_output=output,
            config=config
        )
    
    async def quick_audit(
        self,
        prompt: str,
        output: str
    ) -> Dict[str, Any]:
        """Quick audit - just hallucination check and basic verification."""
        return await self.audit_manager.quick_audit(
            session_id=self._session_id or "",
            agent_id=self._agent_id or self.config.name,
            original_prompt=prompt,
            agent_output=output
        )
    
    # ==================== Helpers ====================
    
    def _get_tokens_used(self) -> int:
        """Get tokens used by this agent in current session."""
        if self._session_id and self._agent_id:
            usage = self.state_manager.get_token_usage(
                session_id=self._session_id,
                agent_id=self._agent_id
            )
            return sum(u.total_tokens for u in usage)
        return 0
    
    def _get_cost_usd(self) -> float:
        """Get cost in USD for this agent in current session."""
        if self._session_id and self._agent_id:
            usage = self.state_manager.get_token_usage(
                session_id=self._session_id,
                agent_id=self._agent_id
            )
            return sum(u.cost_usd for u in usage)
        return 0.0
    
    @property
    def session_id(self) -> Optional[str]:
        return self._session_id
    
    @property
    def agent_id(self) -> Optional[str]:
        return self._agent_id
    
    @property
    def task_id(self) -> Optional[str]:
        return self._current_task.task_id if self._current_task else None