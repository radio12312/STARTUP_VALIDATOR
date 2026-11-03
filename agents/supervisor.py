"""Supervisor Agent - Orchestrates MVP validation pipeline.

The Supervisor agent creates validation plans, runs research agents in parallel,
aggregates findings, and generates final Go/No-Go artifacts.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, AsyncGenerator
from dataclasses import dataclass, field
from enum import Enum
import asyncio
import logging
import json

from agents.base import BaseAgent, AgentConfig, AgentContext
from state.manager import StateManager
from models.router import ModelRouter, TaskType
from models.schemas import ProviderName
from audit.manager import AuditManager, AuditConfig, AuditResult
from tools.mcp_client import AgentMCPClient
from a2a.client import MultiAgentClient
from a2a.protocol import Message, create_user_message, create_data_part
from state.schemas import SessionManifest, AgentRole, ValidationStatus

logger = logging.getLogger(__name__)


class ValidationDepth(str, Enum):
    """Validation depth levels."""
    MVP = "mvp"           # Quick validation (~30 min)
    STANDARD = "standard" # Standard validation (~1-2 hours)
    THOROUGH = "thorough" # Deep validation (~4+ hours)


@dataclass
class ValidationPlan:
    """Plan for validating a startup idea."""
    idea: str
    depth: ValidationDepth
    focus_areas: List[str] = field(default_factory=list)
    stages: List[Dict[str, Any]] = field(default_factory=list)
    estimated_duration_minutes: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StageResult:
    """Result from a validation stage."""
    stage_name: str
    agent_type: str
    status: str
    output: Dict[str, Any]
    audit: Optional[AuditResult] = None
    duration_seconds: float = 0
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return {
            "stage_name": self.stage_name,
            "agent_type": self.agent_type,
            "status": self.status,
            "output": self.output,
            "audit": None,  # AuditResult not easily serializable
            "duration_seconds": self.duration_seconds,
            "error": self.error,
        }


@dataclass
class MVPValidationResult:
    """Complete MVP validation result."""
    session_id: str
    idea: str
    depth: ValidationDepth
    decision: str  # "GO", "NO_GO", "CONDITIONAL"
    confidence: float
    stage_results: List[StageResult]
    market_research: Optional[Dict[str, Any]] = None
    pain_point_validation: Optional[Dict[str, Any]] = None
    audit_summary: Optional[Dict[str, Any]] = None
    token_usage: Optional[Dict[str, Any]] = None
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    artifacts: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return {
            "session_id": self.session_id,
            "idea": self.idea,
            "depth": self.depth.value,
            "decision": self.decision,
            "confidence": self.confidence,
            "stage_results": [sr.to_dict() for sr in self.stage_results],
            "market_research": self.market_research,
            "pain_point_validation": self.pain_point_validation,
            "audit_summary": self.audit_summary,
            "token_usage": self.token_usage,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "artifacts": self.artifacts,
        }


class SupervisorAgent(BaseAgent):
    """Supervisor agent that orchestrates the MVP validation pipeline."""
    
    # Stage definitions for each depth level
    DEPTH_STAGES = {
        ValidationDepth.MVP: [
            {"name": "market_research", "agent": "market_research", "required": True},
            {"name": "pain_point_validation", "agent": "pain_point_validator", "required": True},
        ],
        ValidationDepth.STANDARD: [
            {"name": "market_research", "agent": "market_research", "required": True},
            {"name": "pain_point_validation", "agent": "pain_point_validator", "required": True},
            {"name": "solution_fit", "agent": "solution_fit_analyzer", "required": True},
            {"name": "business_model", "agent": "business_model_validator", "required": True},
        ],
        ValidationDepth.THOROUGH: [
            {"name": "market_research", "agent": "market_research", "required": True},
            {"name": "pain_point_validation", "agent": "pain_point_validator", "required": True},
            {"name": "solution_fit", "agent": "solution_fit_analyzer", "required": True},
            {"name": "business_model", "agent": "business_model_validator", "required": True},
            {"name": "gtm_strategy", "agent": "gtm_strategist", "required": True},
            {"name": "report_generation", "agent": "report_generator", "required": True},
        ]
    }
    
    DEPTH_TIME_ESTIMATES = {
        ValidationDepth.MVP: 30,
        ValidationDepth.STANDARD: 120,
        ValidationDepth.THOROUGH: 240,
    }
    
    def __init__(
        self,
        config: AgentConfig,
        state_manager: StateManager,
        model_router: ModelRouter,
        audit_manager: AuditManager,
        mcp_client: Optional[AgentMCPClient] = None,
        multi_agent_client: Optional[MultiAgentClient] = None,
    ):
        super().__init__(
            config=config,
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client,
            multi_agent_client=multi_agent_client
        )
        self._validation_plan: Optional[ValidationPlan] = None
        self._stage_results: List[StageResult] = []
    
    async def execute(self, context: AgentContext) -> Dict[str, Any]:
        """Execute the full MVP validation pipeline."""
        idea = context.input_data.get("idea", "")
        depth_str = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        
        depth = ValidationDepth(depth_str.lower())
        
        # Create validation plan
        plan = await self._create_validation_plan(idea, depth, focus_areas)
        self._validation_plan = plan
        
        # Save plan as artifact
        self.state_manager.save_artifact(
            session_id=context.session_id,
            name="validation_plan.json",
            content=json.dumps({
                "idea": plan.idea,
                "depth": plan.depth.value,
                "focus_areas": plan.focus_areas,
                "stages": plan.stages,
                "estimated_duration_minutes": plan.estimated_duration_minutes
            }, indent=2).encode(),
            metadata={"type": "validation_plan"}
        )
        
        # Run validation stages
        results = await self._run_validation_stages(context, plan)
        self._stage_results = results
        
        # Aggregate findings and make decision
        final_result = await self._aggregate_and_decide(context, results)
        
        # Save final artifacts
        await self._save_final_artifacts(context, final_result)
        
        return {
            "validation_result": final_result.to_dict(),
            "plan": {
                "depth": plan.depth.value,
                "stages": [s["name"] for s in plan.stages]
            },
            "stages_completed": len([r for r in results if r.status == "completed"]),
            "stages_failed": len([r for r in results if r.status == "failed"])
        }
    
    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate the supervisor's final output."""
        validation_result = output.get("validation_result")
        if not validation_result:
            return await self.audit_output(
                prompt="Validate startup idea",
                output="No validation result produced"
            )
        
        # Handle both dict and object formats
        if hasattr(validation_result, 'idea'):
            idea = validation_result.idea
            decision = validation_result.decision
            confidence = validation_result.confidence
            stage_count = len(validation_result.stage_results)
        else:
            idea = validation_result.get('idea', 'Unknown')
            decision = validation_result.get('decision', 'Unknown')
            confidence = validation_result.get('confidence', 0)
            stage_count = len(validation_result.get('stage_results', []))
        
        # Create summary for audit
        summary = f"""
        MVP Validation Complete for: {idea}
        Decision: {decision}
        Confidence: {confidence:.2f}
        Stages: {stage_count}
        """
        
        return await self.audit_output(
            prompt=f"Validate startup idea: {idea}",
            output=summary,
            task_id=self.task_id
        )
    
    async def _create_validation_plan(
        self,
        idea: str,
        depth: ValidationDepth,
        focus_areas: List[str]
    ) -> ValidationPlan:
        """Create a validation plan based on depth and focus areas."""
        stages = self.DEPTH_STAGES[depth].copy()
        
        # Add focus area specific stages
        if "market" in focus_areas or "tam" in focus_areas:
            # Already included
            pass
        if "pain" in focus_areas or "customer" in focus_areas:
            # Already included
            pass
        
        # Enhance stage configs based on depth
        for stage in stages:
            stage["depth"] = depth.value
            stage["focus_areas"] = focus_areas
            stage["timeout_minutes"] = self._get_stage_timeout(stage["name"], depth)
        
        return ValidationPlan(
            idea=idea,
            depth=depth,
            focus_areas=focus_areas,
            stages=stages,
            estimated_duration_minutes=self.DEPTH_TIME_ESTIMATES[depth],
            metadata={"created_by": "supervisor"}
        )
    
    def _get_stage_timeout(self, stage_name: str, depth: ValidationDepth) -> int:
        """Get timeout for a stage based on depth."""
        base_timeouts = {
            "market_research": 10,
            "pain_point_validation": 15,
            "solution_fit": 15,
            "business_model": 20,
            "gtm_strategy": 15,
            "report_generation": 10,
        }
        
        multiplier = {
            ValidationDepth.MVP: 0.5,
            ValidationDepth.STANDARD: 1.0,
            ValidationDepth.THOROUGH: 2.0,
        }
        
        return int(base_timeouts.get(stage_name, 15) * multiplier[depth])
    
    async def _run_validation_stages(
        self,
        context: AgentContext,
        plan: ValidationPlan
    ) -> List[StageResult]:
        """Run validation stages in parallel where possible."""
        results = []
        
        # Group stages by dependency (for now, run sequentially for MVP)
        # In future, can parallelize independent stages
        for stage_config in plan.stages:
            stage_name = stage_config["name"]
            agent_type = stage_config["agent"]
            
            logger.info(f"Running stage: {stage_name} with agent: {agent_type}")
            
            start_time = datetime.utcnow()
            
            try:
                # Prepare input for research agent
                agent_input = {
                    "idea": plan.idea,
                    "depth": plan.depth.value,
                    "focus_areas": plan.focus_areas,
                    "parent_session_id": context.session_id,
                    "parent_task_id": context.task_id
                }
                
                # Send to agent via A2A
                result = await self._run_agent_stage(agent_type, agent_input, stage_config)
                
                duration = (datetime.utcnow() - start_time).total_seconds()
                
                stage_result = StageResult(
                    stage_name=stage_name,
                    agent_type=agent_type,
                    status="completed",
                    output=result,
                    duration_seconds=duration
                )
                
                # Run audit on stage output
                if "output" in result:
                    audit = await self.audit_output(
                        prompt=f"Stage: {stage_name} for idea: {plan.idea}",
                        output=json.dumps(result.get("output", {}), default=str),
                        task_id=stage_result.stage_name
                    )
                    stage_result.audit = audit
                
            except Exception as e:
                logger.error(f"Stage {stage_name} failed: {e}")
                duration = (datetime.utcnow() - start_time).total_seconds()
                stage_result = StageResult(
                    stage_name=stage_name,
                    agent_type=agent_type,
                    status="failed",
                    output={},
                    duration_seconds=duration,
                    error=str(e)
                )
            
            results.append(stage_result)
            
            # Save stage result
            self.state_manager.save_artifact(
                session_id=context.session_id,
                name=f"stage_{stage_name}.json",
                content=json.dumps({
                    "stage": stage_name,
                    "status": stage_result.status,
                    "output": stage_result.output,
                    "duration_seconds": stage_result.duration_seconds,
                    "error": stage_result.error
                }, indent=2, default=str).encode(),
                metadata={"type": "stage_result", "stage": stage_name}
            )
        
        return results
    
    async def _run_agent_stage(
        self,
        agent_type: str,
        input_data: Dict[str, Any],
        stage_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Run a single agent stage via A2A."""
        # Send task to agent
        task_data = {
            "idea": input_data["idea"],
            "depth": input_data["depth"],
            "focus_areas": input_data["focus_areas"]
        }
        
        # Use A2A streaming for progress updates
        async for task in self.stream_to_agent(agent_type, "", task_data):
            # Check if task is complete
            if task.status.state.value in ["completed", "failed", "cancelled"]:
                # Extract result from artifacts
                for artifact in task.artifacts:
                    for part in artifact.parts:
                        if part.type.value == "data" and part.data:
                            return part.data
                
                # Fallback to text
                text_result = ""
                for artifact in task.artifacts:
                    for part in artifact.parts:
                        if part.type.value == "text" and part.text:
                            text_result += part.text
                
                if text_result:
                    try:
                        return json.loads(text_result)
                    except json.JSONDecodeError:
                        return {"raw_output": text_result}
                
                return {"status": task.status.state.value}
        
        return {"status": "unknown"}
    
    async def _aggregate_and_decide(
        self,
        context: AgentContext,
        results: List[StageResult]
    ) -> MVPValidationResult:
        """Aggregate stage results and make Go/No-Go decision."""
        # Extract key findings
        market_research = None
        pain_point_validation = None
        
        for r in results:
            if r.stage_name == "market_research":
                market_research = r.output
            elif r.stage_name == "pain_point_validation":
                pain_point_validation = r.output
        
        # Calculate decision
        decision, confidence = self._make_decision(market_research, pain_point_validation, results)
        
        # Build audit summary
        audit_summary = self._build_audit_summary(results)
        
        # Get token usage
        token_usage = self._get_session_token_usage(context.session_id)
        
        return MVPValidationResult(
            session_id=context.session_id,
            idea=self._validation_plan.idea,
            depth=self._validation_plan.depth,
            decision=decision,
            confidence=confidence,
            stage_results=results,
            market_research=market_research,
            pain_point_validation=pain_point_validation,
            audit_summary=audit_summary,
            token_usage=token_usage,
            completed_at=datetime.utcnow(),
            artifacts={}
        )
    
    def _make_decision(
        self,
        market_research: Optional[Dict[str, Any]],
        pain_point_validation: Optional[Dict[str, Any]],
        results: List[StageResult]
    ) -> tuple[str, float]:
        """Make Go/No-Go decision based on findings."""
        # Check for critical failures
        failed_required = [r for r in results if r.status == "failed" and any(
            s["name"] == r.stage_name and s.get("required", True) 
            for s in self._validation_plan.stages
        )]
        
        if failed_required:
            return "NO_GO", 0.3
        
        # Score based on available data
        scores = []
        
        # Market score
        if market_research:
            tam = market_research.get("tam_usd", 0)
            sam = market_research.get("sam_usd", 0)
            growth_rate = market_research.get("market_growth_rate", 0)
            
            market_score = 0.0
            if tam > 1e9:  # $1B+ TAM
                market_score += 0.4
            elif tam > 1e8:  # $100M+ TAM
                market_score += 0.3
            elif tam > 1e7:  # $10M+ TAM
                market_score += 0.2
            
            if growth_rate > 0.2:  # 20%+ growth
                market_score += 0.3
            elif growth_rate > 0.1:  # 10%+ growth
                market_score += 0.2
            elif growth_rate > 0.05:  # 5%+ growth
                market_score += 0.1
            
            scores.append(("market", market_score))
        
        # Pain point score
        if pain_point_validation:
            pain_score = pain_point_validation.get("pain_score", 0)
            wtp_signals = pain_point_validation.get("wtp_signals", 0)
            evidence_count = pain_point_validation.get("evidence_count", 0)
            
            pain_total = 0.0
            if pain_score >= 7:
                pain_total += 0.4
            elif pain_score >= 5:
                pain_total += 0.3
            elif pain_score >= 3:
                pain_total += 0.2
            
            if wtp_signals >= 3:
                pain_total += 0.3
            elif wtp_signals >= 1:
                pain_total += 0.2
            
            if evidence_count >= 5:
                pain_total += 0.3
            elif evidence_count >= 3:
                pain_total += 0.2
            elif evidence_count >= 1:
                pain_total += 0.1
            
            scores.append(("pain", pain_total))
        
        # Calculate weighted confidence
        if scores:
            total_score = sum(s[1] for s in scores)
            confidence = min(total_score / len(scores), 1.0)
        else:
            confidence = 0.5
        
        # Make decision
        if confidence >= 0.7:
            decision = "GO"
        elif confidence >= 0.4:
            decision = "CONDITIONAL"
        else:
            decision = "NO_GO"
        
        return decision, confidence
    
    def _build_audit_summary(self, results: List[StageResult]) -> Dict[str, Any]:
        """Build summary of audit results across stages."""
        total_audits = 0
        passed_audits = 0
        total_score = 0.0
        issues = []
        
        for r in results:
            if r.audit:
                total_audits += 1
                if r.audit.passed:
                    passed_audits += 1
                total_score += r.audit.overall_score
                issues.extend(r.audit.flagged_issues)
        
        return {
            "total_stages_audited": total_audits,
            "passed_audits": passed_audits,
            "average_score": total_score / total_audits if total_audits > 0 else 0,
            "total_issues": len(issues),
            "issue_types": list(set(i["type"] for i in issues if "type" in i))
        }
    
    def _get_session_token_usage(self, session_id: str) -> Dict[str, Any]:
        """Get aggregated token usage for session."""
        usage = self.state_manager.get_token_usage(session_id=session_id)
        
        total_tokens = sum(u.total_tokens for u in usage)
        total_cost = sum(u.cost_usd for u in usage)
        
        by_model = {}
        by_agent = {}
        
        for u in usage:
            by_model[u.model] = by_model.get(u.model, 0) + u.total_tokens
            if u.agent_id:
                by_agent[u.agent_id] = by_agent.get(u.agent_id, 0) + u.total_tokens
        
        return {
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost,
            "by_model": by_model,
            "by_agent": by_agent,
            "operation_count": len(usage)
        }
    
    async def _save_final_artifacts(
        self,
        context: AgentContext,
        result: MVPValidationResult
    ) -> None:
        """Save final validation artifacts."""
        # Save complete result
        self.state_manager.save_artifact(
            session_id=context.session_id,
            name="mvp_validation_result.json",
            content=json.dumps({
                "session_id": result.session_id,
                "idea": result.idea,
                "depth": result.depth.value,
                "decision": result.decision,
                "confidence": result.confidence,
                "stage_results": [
                    {
                        "stage": r.stage_name,
                        "status": r.status,
                        "duration_seconds": r.duration_seconds,
                        "error": r.error
                    }
                    for r in result.stage_results
                ],
                "market_research": result.market_research,
                "pain_point_validation": result.pain_point_validation,
                "audit_summary": result.audit_summary,
                "token_usage": result.token_usage,
                "started_at": result.started_at.isoformat(),
                "completed_at": result.completed_at.isoformat() if result.completed_at else None
            }, indent=2, default=str).encode(),
            metadata={"type": "mvp_validation_result"}
        )
        
        # Save decision summary (human-readable)
        decision_md = f"""# MVP Validation Result

**Idea:** {result.idea}
**Depth:** {result.depth.value}
**Decision:** {result.decision}
**Confidence:** {result.confidence:.1%}

## Stage Summary
"""
        for r in result.stage_results:
            status_emoji = "✅" if r.status == "completed" else "❌"
            decision_md += f"- {status_emoji} {r.stage_name}: {r.status} ({r.duration_seconds:.1f}s)\n"
        
        if result.market_research:
            decision_md += f"""
## Market Research
- **TAM:** ${result.market_research.get('tam_usd', 0):,.0f}
- **SAM:** ${result.market_research.get('sam_usd', 0):,.0f}
- **SOM:** ${result.market_research.get('som_usd', 0):,.0f}
- **Growth Rate:** {result.market_research.get('market_growth_rate', 0):.1%}
- **Top Trends:** {', '.join(result.market_research.get('top_trends', [])[:3])}
"""
        
        if result.pain_point_validation:
            decision_md += f"""
## Pain Point Validation
- **Pain Score:** {result.pain_point_validation.get('pain_score', 0)}/10
- **WTP Signals:** {result.pain_point_validation.get('wtp_signals', 0)}
- **Evidence Count:** {result.pain_point_validation.get('evidence_count', 0)}
- **Top Pain Points:** {', '.join(result.pain_point_validation.get('top_pain_points', [])[:3])}
"""
        
        decision_md += f"""
## Audit Summary
- **Stages Audited:** {result.audit_summary.get('total_stages_audited', 0)}
- **Passed:** {result.audit_summary.get('passed_audits', 0)}
- **Average Score:** {result.audit_summary.get('average_score', 0):.2f}
- **Issues Found:** {result.audit_summary.get('total_issues', 0)}

## Token Usage
- **Total Tokens:** {result.token_usage.get('total_tokens', 0):,}
- **Total Cost:** ${result.token_usage.get('total_cost_usd', 0):.4f}
"""
        
        self.state_manager.save_artifact(
            session_id=context.session_id,
            name="decision_summary.md",
            content=decision_md.encode(),
            metadata={"type": "decision_summary"}
        )
        
        # Update session with final decision
        session = self.state_manager.get_session(context.session_id)
        if session:
            session.metadata["validation_decision"] = result.decision
            session.metadata["validation_confidence"] = result.confidence
            session.metadata["validation_depth"] = result.depth.value
            self.state_manager.update_session(session)


# Convenience function for creating supervisor
def create_supervisor_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
    multi_agent_client: Optional[MultiAgentClient] = None,
) -> SupervisorAgent:
    """Create a configured supervisor agent."""
    config = AgentConfig(
        role=AgentRole.ORCHESTRATOR,
        name="supervisor",
        system_prompt="""You are the Supervisor Agent for a startup validation system.
Your role is to orchestrate the validation of startup ideas by coordinating
specialized research agents and making Go/No-Go decisions based on evidence.

Key responsibilities:
1. Create validation plans based on depth (MVP/Standard/Thorough)
2. Coordinate parallel execution of research agents
3. Aggregate findings from all agents
4. Apply decision framework to produce Go/No-Go/Conditional verdict
5. Generate audit reports and artifacts

Decision criteria:
- Market size (TAM/SAM/SOM) and growth
- Pain point severity and evidence
- Willingness to pay signals
- Competitive landscape
- Solution differentiation
- Business model viability

Be rigorous but practical. Favor evidence over opinion.""",
        task_type=TaskType.COMPLEX,
        temperature=0.5,
    )
    
    return SupervisorAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client,
        multi_agent_client=multi_agent_client
    )