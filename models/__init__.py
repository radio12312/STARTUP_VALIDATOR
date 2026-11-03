"""Models package - unified interface for all model providers and routing."""

from .schemas import (
    TaskType,
    ProviderName,
    ModelResponse,
    TokenUsage,
    ProviderConfig,
    RouterConfig,
    CompletionRequest,
    HealthCheckResult,
)

from .providers import (
    BaseProvider,
    OllamaProvider,
    GroqProvider,
    TogetherProvider,
    OpenRouterProvider,
    get_provider_class,
    PROVIDER_MAP,
)

from .router import ModelRouter

__all__ = [
    # Schemas
    "TaskType",
    "ProviderName",
    "ModelResponse",
    "TokenUsage",
    "ProviderConfig",
    "RouterConfig",
    "CompletionRequest",
    "HealthCheckResult",
    # Providers
    "BaseProvider",
    "OllamaProvider",
    "GroqProvider",
    "TogetherProvider",
    "OpenRouterProvider",
    "get_provider_class",
    "PROVIDER_MAP",
    # Router
    "ModelRouter",
]

# Version
__version__ = "0.1.0"