"""Model router with dynamic model selection and fallback chain."""

import logging
from typing import Optional, Dict, Any, List
from enum import Enum

from .schemas import (
    ProviderName,
    TaskType,
    CompletionRequest,
    ModelResponse,
    ProviderConfig,
    RouterConfig,
    HealthCheckResult,
)
from .providers import (
    BaseProvider,
    OllamaProvider,
    GroqProvider,
    TogetherProvider,
    OpenRouterProvider,
    get_provider_class,
)

logger = logging.getLogger(__name__)


class ModelRouter:
    """Routes requests to appropriate model providers with fallback."""
    
    def __init__(
        self,
        provider_configs: Dict[ProviderName, ProviderConfig],
        router_config: RouterConfig,
    ):
        self.provider_configs = provider_configs
        self.router_config = router_config
        self.providers: Dict[ProviderName, BaseProvider] = {}
        self._initialize_providers()
    
    def _initialize_providers(self) -> None:
        """Initialize all enabled providers."""
        provider_classes = {
            ProviderName.LOCAL: OllamaProvider,
            ProviderName.GROQ: GroqProvider,
            ProviderName.TOGETHER: TogetherProvider,
            ProviderName.OPENROUTER: OpenRouterProvider,
        }
        
        for provider_name, config in self.provider_configs.items():
            if config.enabled and provider_name in provider_classes:
                try:
                    self.providers[provider_name] = provider_classes[provider_name](config)
                    logger.info(f"Initialized provider: {provider_name}")
                except Exception as e:
                    logger.warning(f"Failed to initialize {provider_name}: {e}")
    
    def determine_task_type(self, request: CompletionRequest) -> TaskType:
        """Determine task type from request for routing."""
        if request.task_type:
            return request.task_type
        
        # Estimate context size from prompt
        prompt_length = len(request.prompt)
        estimated_tokens = prompt_length // 4  # Rough estimation
        
        # Add system prompt if present
        if request.system_prompt:
            estimated_tokens += len(request.system_prompt) // 4
        
        # Add max_tokens if specified
        if request.max_tokens:
            estimated_tokens += request.max_tokens
        
        routing_rules = self.router_config.routing_rules
        
        # Check complex task (large context)
        complex_threshold = routing_rules.get("complex_task", {}).get("min_context", 32768)
        if estimated_tokens >= complex_threshold:
            return TaskType.COMPLEX
        
        # Check simple task (small context)
        simple_threshold = routing_rules.get("simple_task", {}).get("max_context", 4096)
        if estimated_tokens <= simple_threshold:
            return TaskType.SIMPLE
        
        # Default to reasoning for medium tasks
        return TaskType.REASONING
    
    def select_provider(self, task_type: TaskType, preferred: Optional[ProviderName] = None) -> ProviderName:
        """Select provider based on task type and fallback chain."""
        routing_rules = self.router_config.routing_rules
        
        # If preferred provider is specified and available, use it
        if preferred and preferred in self.providers:
            return preferred
        
        # Map task type to provider
        task_provider_map = {
            TaskType.SIMPLE: routing_rules.get("simple_task", {}).get("provider", "local"),
            TaskType.REASONING: routing_rules.get("reasoning_task", {}).get("provider", "groq"),
            TaskType.COMPLEX: routing_rules.get("complex_task", {}).get("provider", "together"),
        }
        
        preferred_provider = task_provider_map.get(task_type)
        
        # Try preferred provider first
        if preferred_provider:
            try:
                provider_name = ProviderName(preferred_provider)
                if provider_name in self.providers:
                    return provider_name
            except ValueError:
                pass
        
        # Fall back to fallback chain
        for provider_name in self.router_config.fallback_chain:
            if provider_name in self.providers:
                logger.info(f"Falling back to {provider_name} for {task_type}")
                return provider_name
        
        # Last resort - return first available
        if self.providers:
            return list(self.providers.keys())[0]
        
        raise RuntimeError("No providers available")
    
    def select_model(self, provider_name: ProviderName, task_type: TaskType) -> str:
        """Select model for provider based on task type."""
        routing_rules = self.router_config.routing_rules
        provider_key = provider_name.value
        
        task_model_map = {
            TaskType.SIMPLE: routing_rules.get("simple_task", {}).get("model"),
            TaskType.REASONING: routing_rules.get("reasoning_task", {}).get("model"),
            TaskType.COMPLEX: routing_rules.get("complex_task", {}).get("model"),
        }
        
        model = task_model_map.get(task_type)
        if model:
            return model
        
        # Fall back to provider's default
        return self.providers[provider_name].default_model
    
    async def complete(self, request: CompletionRequest) -> ModelResponse:
        """Complete request with automatic provider selection and fallback."""
        task_type = self.determine_task_type(request)
        logger.info(f"Task type determined: {task_type}")
        
        # Try providers in order
        tried_providers: List[ProviderName] = []
        
        # First try the preferred/selected provider
        primary_provider = self.select_provider(task_type, request.provider)
        providers_to_try = [primary_provider]
        
        # Add fallback chain
        for p in self.router_config.fallback_chain:
            if p not in tried_providers and p != primary_provider:
                providers_to_try.append(p)
        
        last_error = None
        for provider_name in providers_to_try:
            if provider_name not in self.providers:
                continue
            
            tried_providers.append(provider_name)
            provider = self.providers[provider_name]
            model = self.select_model(provider_name, task_type)
            
            # Create request with selected model
            provider_request = CompletionRequest(
                prompt=request.prompt,
                model=model,
                provider=provider_name,
                task_type=task_type,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                system_prompt=request.system_prompt,
                stream=request.stream,
                extra_params=request.extra_params,
            )
            
            try:
                logger.info(f"Trying provider: {provider_name} with model: {model}")
                response = await provider.complete(provider_request)
                response.metadata = response.metadata or {}
                response.metadata["task_type"] = task_type.value
                response.metadata["tried_providers"] = [p.value for p in tried_providers]
                return response
            except Exception as e:
                last_error = e
                logger.warning(f"Provider {provider_name} failed: {e}")
                continue
        
        # All providers failed
        raise RuntimeError(f"All providers failed. Last error: {last_error}")
    
    async def complete_stream(
        self, request: CompletionRequest
    ):
        """Stream completion with automatic provider selection."""
        task_type = self.determine_task_type(request)
        provider_name = self.select_provider(task_type, request.provider)
        model = self.select_model(provider_name, task_type)
        
        provider = self.providers[provider_name]
        provider_request = CompletionRequest(
            prompt=request.prompt,
            model=model,
            provider=provider_name,
            task_type=task_type,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            system_prompt=request.system_prompt,
            stream=True,
            extra_params=request.extra_params,
        )
        
        async for chunk in provider.complete_stream(provider_request):
            yield chunk
    
    async def health_check_all(self) -> Dict[ProviderName, HealthCheckResult]:
        """Check health of all providers."""
        results = {}
        for name, provider in self.providers.items():
            results[name] = await provider.health_check()
        return results
    
    def get_available_providers(self) -> List[ProviderName]:
        """Get list of available providers."""
        return list(self.providers.keys())
    
    def get_token_usage(self) -> Dict[str, Any]:
        """Get aggregated token usage across all providers."""
        usage = {}
        for name, provider in self.providers.items():
            usage[name.value] = provider.get_token_usage()
        return usage
    
    async def close(self) -> None:
        """Close all provider connections."""
        for provider in self.providers.values():
            await provider.close()