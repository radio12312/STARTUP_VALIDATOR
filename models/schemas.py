"""Pydantic models for model providers and router."""

from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class TaskType(str, Enum):
    """Type of task for model routing."""
    SIMPLE = "simple"
    REASONING = "reasoning"
    COMPLEX = "complex"
    UNKNOWN = "unknown"


class ProviderName(str, Enum):
    """Supported model providers."""
    LOCAL = "local"
    GROQ = "groq"
    TOGETHER = "together"
    OPENROUTER = "openrouter"


class ModelResponse(BaseModel):
    """Standardized response from any model provider."""
    model_config = ConfigDict(extra="allow")
    
    content: str
    model: str
    provider: ProviderName
    usage: Optional[Dict[str, int]] = Field(default_factory=dict)
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)
    latency_ms: Optional[float] = None


class TokenUsage(BaseModel):
    """Token usage tracking."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    provider: ProviderName = ProviderName.LOCAL


class ProviderConfig(BaseModel):
    """Configuration for a model provider."""
    model_config = ConfigDict(extra="allow")
    
    enabled: bool = True
    model: str
    timeout: int = 60
    max_context: int = 4096
    temperature: float = 0.7
    api_key: Optional[str] = None
    base_url: Optional[str] = None


class RouterConfig(BaseModel):
    """Configuration for model router."""
    fallback_chain: List[ProviderName] = Field(
        default_factory=lambda: [
            ProviderName.LOCAL,
            ProviderName.GROQ,
            ProviderName.TOGETHER,
            ProviderName.OPENROUTER,
        ]
    )
    routing_rules: Dict[str, Any] = Field(default_factory=dict)
    retry_attempts: int = 3
    retry_min_wait: float = 1.0
    retry_max_wait: float = 10.0


class CompletionRequest(BaseModel):
    """Request for model completion."""
    prompt: str
    model: Optional[str] = None
    provider: Optional[ProviderName] = None
    task_type: Optional[TaskType] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    system_prompt: Optional[str] = None
    stream: bool = False
    extra_params: Dict[str, Any] = Field(default_factory=dict)


class HealthCheckResult(BaseModel):
    """Health check result for a provider."""
    provider: ProviderName
    healthy: bool
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    model: Optional[str] = None