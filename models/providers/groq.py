"""Groq model provider."""

import asyncio
import logging
from typing import Optional, Dict, Any, AsyncGenerator
from groq import AsyncGroq
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..schemas import (
    ProviderConfig,
    CompletionRequest,
    ModelResponse,
    HealthCheckResult,
    ProviderName,
)
from .base import BaseProvider

logger = logging.getLogger(__name__)


class GroqProvider(BaseProvider):
    """Groq model provider."""
    
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.api_key = config.api_key
        self.client: Optional[AsyncGroq] = None
    
    @property
    def provider_name(self) -> ProviderName:
        return ProviderName.GROQ
    
    @property
    def default_model(self) -> str:
        return self.config.model or "llama-3.1-70b-versatile"
    
    async def _get_client(self) -> AsyncGroq:
        """Get or create Groq client."""
        if self.client is None:
            if not self.api_key:
                raise ValueError("GROQ_API_KEY not configured")
            self.client = AsyncGroq(api_key=self.api_key)
        return self.client
    
    async def close(self) -> None:
        """Close client (no-op for Groq)."""
        pass
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    async def complete(self, request: CompletionRequest) -> ModelResponse:
        """Complete a prompt using Groq."""
        client = await self._get_client()
        model = request.model or self.default_model
        
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        
        start = asyncio.get_event_loop().time()
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=request.temperature or self.config.temperature,
            max_tokens=request.max_tokens,
            stream=False,
            **request.extra_params,
        )
        latency_ms = (asyncio.get_event_loop().time() - start) * 1000
        
        usage = {
            "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
            "completion_tokens": response.usage.completion_tokens if response.usage else 0,
            "total_tokens": response.usage.total_tokens if response.usage else 0,
        }
        
        self._track_usage(model, usage)
        
        return self._create_response(
            content=response.choices[0].message.content or "",
            model=model,
            usage=usage,
            metadata={"finish_reason": response.choices[0].finish_reason},
            latency_ms=latency_ms,
        )
    
    async def complete_stream(
        self, request: CompletionRequest
    ) -> AsyncGenerator[str, None]:
        """Stream completion from Groq."""
        client = await self._get_client()
        model = request.model or self.default_model
        
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        
        stream = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=request.temperature or self.config.temperature,
            max_tokens=request.max_tokens,
            stream=True,
            **request.extra_params,
        )
        
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    
    async def health_check(self) -> HealthCheckResult:
        """Check if Groq API is accessible."""
        try:
            client = await self._get_client()
            start = asyncio.get_event_loop().time()
            
            # Make a minimal request to check health
            response = await client.chat.completions.create(
                model=self.default_model,
                messages=[{"role": "user", "content": "test"}],
                max_tokens=1,
            )
            latency_ms = (asyncio.get_event_loop().time() - start) * 1000
            
            return HealthCheckResult(
                provider=self.provider_name,
                healthy=True,
                latency_ms=latency_ms,
                model=self.default_model,
            )
        except Exception as e:
            logger.warning(f"Groq health check failed: {e}")
            return HealthCheckResult(
                provider=self.provider_name,
                healthy=False,
                error=str(e),
                model=self.default_model,
            )