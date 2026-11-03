"""Token usage tracking with cost calculation."""

import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from collections import defaultdict

from state.manager import StateManager
from models.router import ModelRouter
from models.schemas import ProviderName
from state.schemas import TokenSummary

logger = logging.getLogger(__name__)


class OperationType(str, Enum):
    """Types of operations for token tracking."""
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    SOURCE_VERIFICATION = "source_verification"
    HALLUCINATION_DETECTION = "hallucination_detection"
    CONFIDENCE_SCORING = "confidence_scoring"
    AGENT_EXECUTION = "agent_execution"
    CROSS_VALIDATION = "cross_validation"


# Model pricing (USD per 1M tokens) - as of 2024
MODEL_PRICING = {
    # OpenAI models (via OpenRouter)
    "gpt-4": {"input": 30.0, "output": 60.0},
    "gpt-4-turbo": {"input": 10.0, "output": 30.0},
    "gpt-4o": {"input": 5.0, "output": 15.0},
    "gpt-4o-mini": {"input": 0.15, "output": 0.6},
    "gpt-3.5-turbo": {"input": 0.5, "output": 1.5},
    
    # Anthropic (via OpenRouter)
    "claude-3-opus": {"input": 15.0, "output": 75.0},
    "claude-3-sonnet": {"input": 3.0, "output": 15.0},
    "claude-3-haiku": {"input": 0.25, "output": 1.25},
    "claude-3.5-sonnet": {"input": 3.0, "output": 15.0},
    
    # Groq (free tier, but include for completeness)
    "llama-3.1-70b-versatile": {"input": 0.59, "output": 0.79},
    "llama-3.1-8b-instant": {"input": 0.05, "output": 0.08},
    "mixtral-8x7b": {"input": 0.24, "output": 0.24},
    "gemma-7b-it": {"input": 0.07, "output": 0.07},
    
    # Together AI
    "meta-llama/Llama-3.1-70B-Instruct-Turbo": {"input": 0.88, "output": 0.88},
    "meta-llama/Llama-3.1-8B-Instruct-Turbo": {"input": 0.18, "output": 0.18},
    "mistralai/Mixtral-8x7B-Instruct-v0.1": {"input": 0.6, "output": 0.6},
    
    # Local (Ollama) - no cost
    "llama3": {"input": 0.0, "output": 0.0},
    "mistral": {"input": 0.0, "output": 0.0},
    "codellama": {"input": 0.0, "output": 0.0},
}


@dataclass
class TokenUsageRecord:
    """Extended token usage record with cost."""
    session_id: Optional[str]
    agent_id: Optional[str]
    model: str
    provider: ProviderName
    operation: OperationType
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CostSummary:
    """Cost summary for a session or agent."""
    total_tokens: int
    total_cost_usd: float
    by_model: Dict[str, Dict[str, Any]]
    by_provider: Dict[str, Dict[str, Any]]
    by_operation: Dict[str, Dict[str, Any]]
    efficiency: float  # tokens per verified claim (if applicable)


@dataclass
class EfficiencyMetrics:
    """Efficiency metrics for token usage."""
    tokens_per_verified_claim: float
    cost_per_verified_claim: float
    tokens_per_task: float
    cost_per_task: float
    verification_success_rate: float


class TokenTracker:
    """Tracks token usage and calculates costs."""
    
    def __init__(
        self,
        state_manager: StateManager,
        model_router: ModelRouter,
        config: Optional[Dict[str, Any]] = None
    ):
        self.state_manager = state_manager
        self.model_router = model_router
        self.config = config or {}
        self.pricing = {**MODEL_PRICING, **self.config.get("custom_pricing", {})}
        
    def _get_model_pricing(self, model: str, provider: ProviderName) -> Dict[str, float]:
        """Get pricing for a model."""
        # Try exact match first
        if model in self.pricing:
            return self.pricing[model]
            
        # Try partial match
        for key, pricing in self.pricing.items():
            if key.lower() in model.lower() or model.lower() in key.lower():
                return pricing
                
        # Provider defaults
        provider_defaults = {
            ProviderName.LOCAL: {"input": 0.0, "output": 0.0},
            ProviderName.GROQ: {"input": 0.27, "output": 0.27},  # Average
            ProviderName.TOGETHER: {"input": 0.6, "output": 0.6},  # Average
            ProviderName.OPENROUTER: {"input": 2.0, "output": 6.0},  # Average
        }
        
        return provider_defaults.get(provider, {"input": 1.0, "output": 3.0})
        
    def calculate_cost(
        self,
        model: str,
        provider: ProviderName,
        prompt_tokens: int,
        completion_tokens: int
    ) -> float:
        """Calculate cost in USD for token usage."""
        pricing = self._get_model_pricing(model, provider)
        
        input_cost = (prompt_tokens / 1_000_000) * pricing["input"]
        output_cost = (completion_tokens / 1_000_000) * pricing["output"]
        
        return input_cost + output_cost
        
    def log_usage(
        self,
        model: str,
        provider: ProviderName,
        operation: OperationType,
        prompt_tokens: int,
        completion_tokens: int,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> TokenUsageRecord:
        """Log token usage and calculate cost."""
        total_tokens = prompt_tokens + completion_tokens
        cost = self.calculate_cost(model, provider, prompt_tokens, completion_tokens)
        
        record = TokenUsageRecord(
            session_id=session_id,
            agent_id=agent_id,
            model=model,
            provider=provider,
            operation=operation,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost,
            timestamp=datetime.utcnow(),
            metadata=metadata or {}
        )
        
        # Log to state manager
        self.state_manager.log_token_usage(
            model=model,
            provider=provider.value,
            operation=operation.value,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost,
            session_id=session_id,
            agent_id=agent_id,
            metadata=metadata
        )
        
        logger.info(
            f"Token usage: {model} ({provider.value}) - "
            f"{prompt_tokens}+{completion_tokens}={total_tokens} tokens, ${cost:.6f}"
        )
        
        return record
        
    def get_session_summary(self, session_id: str) -> CostSummary:
        """Get cost summary for a session."""
        usage = self.state_manager.get_token_usage(session_id=session_id)
        
        total_tokens = sum(u.total_tokens for u in usage)
        total_cost = sum(u.cost_usd for u in usage)
        
        by_model = defaultdict(lambda: {"tokens": 0, "cost": 0.0, "calls": 0})
        by_provider = defaultdict(lambda: {"tokens": 0, "cost": 0.0, "calls": 0})
        by_operation = defaultdict(lambda: {"tokens": 0, "cost": 0.0, "calls": 0})
        
        for u in usage:
            by_model[u.model]["tokens"] += u.total_tokens
            by_model[u.model]["cost"] += u.cost_usd
            by_model[u.model]["calls"] += 1
            
            by_provider[u.provider]["tokens"] += u.total_tokens
            by_provider[u.provider]["cost"] += u.cost_usd
            by_provider[u.provider]["calls"] += 1
            
            by_operation[u.operation]["tokens"] += u.total_tokens
            by_operation[u.operation]["cost"] += u.cost_usd
            by_operation[u.operation]["calls"] += 1
            
        return CostSummary(
            total_tokens=total_tokens,
            total_cost_usd=total_cost,
            by_model=dict(by_model),
            by_provider=dict(by_provider),
            by_operation=dict(by_operation),
            efficiency=0.0  # Calculated separately
        )
        
    def get_agent_summary(self, session_id: str, agent_id: str) -> CostSummary:
        """Get cost summary for a specific agent."""
        usage = self.state_manager.get_token_usage(session_id=session_id, agent_id=agent_id)
        
        total_tokens = sum(u.total_tokens for u in usage)
        total_cost = sum(u.cost_usd for u in usage)
        
        by_model = defaultdict(lambda: {"tokens": 0, "cost": 0.0, "calls": 0})
        by_provider = defaultdict(lambda: {"tokens": 0, "cost": 0.0, "calls": 0})
        by_operation = defaultdict(lambda: {"tokens": 0, "cost": 0.0, "calls": 0})
        
        for u in usage:
            by_model[u.model]["tokens"] += u.total_tokens
            by_model[u.model]["cost"] += u.cost_usd
            by_model[u.model]["calls"] += 1
            
            by_provider[u.provider]["tokens"] += u.total_tokens
            by_provider[u.provider]["cost"] += u.cost_usd
            by_provider[u.provider]["calls"] += 1
            
            by_operation[u.operation]["tokens"] += u.total_tokens
            by_operation[u.operation]["cost"] += u.cost_usd
            by_operation[u.operation]["calls"] += 1
            
        return CostSummary(
            total_tokens=total_tokens,
            total_cost_usd=total_cost,
            by_model=dict(by_model),
            by_provider=dict(by_provider),
            by_operation=dict(by_operation),
            efficiency=0.0
        )
        
    def calculate_efficiency(
        self,
        session_id: str,
        verified_claims: int = 0,
        completed_tasks: int = 0
    ) -> EfficiencyMetrics:
        """Calculate efficiency metrics."""
        summary = self.get_session_summary(session_id)
        
        tokens_per_claim = (
            summary.total_tokens / verified_claims if verified_claims > 0 else 0
        )
        cost_per_claim = (
            summary.total_cost_usd / verified_claims if verified_claims > 0 else 0
        )
        tokens_per_task = (
            summary.total_tokens / completed_tasks if completed_tasks > 0 else 0
        )
        cost_per_task = (
            summary.total_cost_usd / completed_tasks if completed_tasks > 0 else 0
        )
        
        # Get validation success rate
        validations = self.state_manager.list_validations(session_id)
        passed = sum(1 for v in validations if v.status.value == "passed")
        total_validations = len(validations)
        success_rate = passed / total_validations if total_validations > 0 else 0
        
        return EfficiencyMetrics(
            tokens_per_verified_claim=tokens_per_claim,
            cost_per_verified_claim=cost_per_claim,
            tokens_per_task=tokens_per_task,
            cost_per_task=cost_per_task,
            verification_success_rate=success_rate
        )
        
    def get_provider_comparison(self, session_id: str) -> List[Dict[str, Any]]:
        """Compare providers by cost and performance."""
        usage = self.state_manager.get_token_usage(session_id=session_id)
        
        provider_stats = defaultdict(lambda: {
            "total_tokens": 0,
            "total_cost": 0.0,
            "calls": 0,
            "models": set(),
            "operations": set()
        })
        
        for u in usage:
            stats = provider_stats[u.provider]
            stats["total_tokens"] += u.total_tokens
            stats["total_cost"] += u.cost_usd
            stats["calls"] += 1
            stats["models"].add(u.model)
            stats["operations"].add(u.operation)
            
        comparison = []
        for provider, stats in provider_stats.items():
            comparison.append({
                "provider": provider,
                "total_tokens": stats["total_tokens"],
                "total_cost_usd": stats["total_cost"],
                "avg_cost_per_call": stats["total_cost"] / stats["calls"] if stats["calls"] > 0 else 0,
                "avg_tokens_per_call": stats["total_tokens"] / stats["calls"] if stats["calls"] > 0 else 0,
                "models_used": list(stats["models"]),
                "operations": list(stats["operations"]),
                "call_count": stats["calls"]
            })
            
        # Sort by cost efficiency (tokens per dollar)
        comparison.sort(key=lambda x: x["total_tokens"] / x["total_cost_usd"] if x["total_cost_usd"] > 0 else float('inf'), reverse=True)
        
        return comparison
        
    def estimate_cost(
        self,
        model: str,
        provider: ProviderName,
        estimated_prompt_tokens: int,
        estimated_completion_tokens: int
    ) -> Dict[str, Any]:
        """Estimate cost for a planned operation."""
        pricing = self._get_model_pricing(model, provider)
        
        input_cost = (estimated_prompt_tokens / 1_000_000) * pricing["input"]
        output_cost = (estimated_completion_tokens / 1_000_000) * pricing["output"]
        total_cost = input_cost + output_cost
        
        return {
            "model": model,
            "provider": provider.value,
            "estimated_prompt_tokens": estimated_prompt_tokens,
            "estimated_completion_tokens": estimated_completion_tokens,
            "estimated_total_tokens": estimated_prompt_tokens + estimated_completion_tokens,
            "estimated_cost_usd": total_cost,
            "pricing_used": pricing
        }
        
    def get_budget_status(
        self,
        session_id: str,
        budget_usd: float
    ) -> Dict[str, Any]:
        """Check budget status for a session."""
        summary = self.get_session_summary(session_id)
        
        return {
            "budget_usd": budget_usd,
            "spent_usd": summary.total_cost_usd,
            "remaining_usd": budget_usd - summary.total_cost_usd,
            "percent_used": (summary.total_cost_usd / budget_usd * 100) if budget_usd > 0 else 0,
            "is_over_budget": summary.total_cost_usd > budget_usd,
            "total_tokens": summary.total_tokens
        }