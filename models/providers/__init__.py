"""Model providers package."""

from .base import BaseProvider
from .local import OllamaProvider
from .groq import GroqProvider
from .together import TogetherProvider
from .openrouter import OpenRouterProvider

__all__ = [
    "BaseProvider",
    "OllamaProvider",
    "GroqProvider",
    "TogetherProvider",
    "OpenRouterProvider",
]

# Provider registry for easy access
PROVIDER_MAP = {
    "local": OllamaProvider,
    "groq": GroqProvider,
    "together": TogetherProvider,
    "openrouter": OpenRouterProvider,
}


def get_provider_class(name: str):
    """Get provider class by name."""
    return PROVIDER_MAP.get(name.lower())