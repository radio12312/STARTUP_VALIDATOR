"""Base provider interface and common functionality."""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, AsyncGenerator
import time
import logging

from ..schemas import (
    ModelResponse,
    ProviderConfig,
    CompletionRequest,
    HealthCheckResult,
    ProviderName,
    TokenUsage,
)

logger = logging.getLogger(__name__)


class BaseProvider(ABC):
    """Abstract base class for all model providers."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self._token_usage: Dict[str, TokenUsage] = {}
    
    @property
    @abstractmethod
    def provider_name(self) -> ProviderName:
        """Return the provider name."""
        pass
    
    @property
    @abstractmethod
    def default_model(self) -> str:
        """Return the default model name."""
        pass
    
    @abstractmethod
    async def complete(self, request: CompletionRequest) -> ModelResponse:
        """Complete a prompt and return response."""
        pass
    
    @abstractmethod
    async def complete_stream(
        self, request: CompletionRequest
    ) -> AsyncGenerator[str, None]:
        """Stream completion tokens."""
        pass
    
    @abstractmethod
    async def health_check(self) -> HealthCheckResult:
        """Check if provider is healthy."""
        pass
    
    def _create_response(
        self,
        content: str,
        model: str,
        usage: Optional[Dict[str, int]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        latency_ms: Optional[float] = None,
    ) -> ModelResponse:
        """Create standardized model response."""
        return ModelResponse(
            content=content,
            model=model,
            provider=self.provider_name,
            usage=usage or {},
            metadata=metadata or {},
            latency_ms=latency_ms,
        )
    
    def _track_usage(self, model: str, usage: Dict[str, int]) -> TokenUsage:
        """Track token usage for a model."""
        token_usage = TokenUsage(
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
            model=model,
            provider=self.provider_name,
        )
        self._token_usage[model] = token_usage
        return token_usage
    
    def get_token_usage(self, model: Optional[str] = None) -> Dict[str, TokenUsage]:
        """Get tracked token usage."""
        if model:
            return {model: self._token_usage.get(model, TokenUsage(model=model, provider=self.provider_name))}
        return self._token_usage.copy()
    
    def reset_token_usage(self) -> None:
        """Reset token usage tracking."""
        self._token_usage.clear()
    
    async def _measure_latency(self, func, *args, **kwargs) -> tuple:
        """Measure execution latency of an async function."""
        start = time.perf_counter()
        result = await func(*args, **kwargs)
        latency_ms = (time.perf_counter() - start) * 1000
        return result, latency_ms