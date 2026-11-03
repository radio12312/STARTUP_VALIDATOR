"""Together AI model provider."""

import asyncio
import logging
from typing import Optional, Dict, Any, AsyncGenerator
from openai import AsyncOpenAI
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


class TogetherProvider(BaseProvider):
    """Together AI model provider (OpenAI-compatible API)."""
    
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.api_key = config.api_key
        self.base_url = config.base_url or "https://api.together.xyz/v1"
        self.client: Optional[AsyncOpenAI] = None
    
    @property
    def provider_name(self) -> ProviderName:
        return ProviderName.TOGETHER
    
    @property
    def default_model(self) -> str:
        return self.config.model or "meta-llama/Llama-3.1-405B-Instruct-Turbo"
    
    async def _get_client(self) -> AsyncOpenAI:
        """Get or create Together AI client."""
        if self.client is None:
            if not self.api_key:
                raise ValueError("TOGETHER_API_KEY not configured")
            self.client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        return self.client
    
    async def close(self) -> None:
        """Close client."""
        if self.client:
            await self.client.close()
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    async def complete(self, request: CompletionRequest) -> ModelResponse:
        """Complete a prompt using Together AI."""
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
        """Stream completion from Together AI."""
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
        """Check if Together AI API is accessible."""
        try:
            client = await self._get_client()
            start = asyncio.get_event_loop().time()
            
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
            logger.warning(f"Together AI health check failed: {e}")
            return HealthCheckResult(
                provider=self.provider_name,
                healthy=False,
                error=str(e),
                model=self.default_model,
            )