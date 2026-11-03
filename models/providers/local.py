"""Ollama local model provider."""

import asyncio
import logging
from typing import Optional, Dict, Any, AsyncGenerator
import httpx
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


class OllamaProvider(BaseProvider):
    """Ollama local model provider."""
    
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.base_url = config.base_url or config.api_key or "http://localhost:11434"
        self.client: Optional[httpx.AsyncClient] = None
    
    @property
    def provider_name(self) -> ProviderName:
        return ProviderName.LOCAL
    
    @property
    def default_model(self) -> str:
        return self.config.model or "llama3.1:8b"
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self.client is None or self.client.is_closed:
            self.client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.config.timeout),
            )
        return self.client
    
    async def close(self) -> None:
        """Close HTTP client."""
        if self.client and not self.client.is_closed:
            await self.client.aclose()
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.RequestError, httpx.TimeoutException)),
        reraise=True,
    )
    async def complete(self, request: CompletionRequest) -> ModelResponse:
        """Complete a prompt using Ollama."""
        client = await self._get_client()
        model = request.model or self.default_model
        
        payload = {
            "model": model,
            "prompt": request.prompt,
            "stream": False,
            "options": {
                "temperature": request.temperature or self.config.temperature,
            },
        }
        
        if request.system_prompt:
            payload["system"] = request.system_prompt
        
        if request.max_tokens:
            payload["options"]["num_predict"] = request.max_tokens
        
        # Add extra params
        payload["options"].update(request.extra_params)
        
        start = asyncio.get_event_loop().time()
        response = await client.post("/api/generate", json=payload)
        response.raise_for_status()
        data = response.json()
        latency_ms = (asyncio.get_event_loop().time() - start) * 1000
        
        # Extract usage from Ollama response
        usage = {
            "prompt_tokens": data.get("prompt_eval_count", 0),
            "completion_tokens": data.get("eval_count", 0),
            "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
        }
        
        self._track_usage(model, usage)
        
        return self._create_response(
            content=data.get("response", ""),
            model=model,
            usage=usage,
            metadata={"done": data.get("done", True)},
            latency_ms=latency_ms,
        )
    
    async def complete_stream(
        self, request: CompletionRequest
    ) -> AsyncGenerator[str, None]:
        """Stream completion from Ollama."""
        client = await self._get_client()
        model = request.model or self.default_model
        
        payload = {
            "model": model,
            "prompt": request.prompt,
            "stream": True,
            "options": {
                "temperature": request.temperature or self.config.temperature,
            },
        }
        
        if request.system_prompt:
            payload["system"] = request.system_prompt
        
        if request.max_tokens:
            payload["options"]["num_predict"] = request.max_tokens
        
        payload["options"].update(request.extra_params)
        
        async with client.stream("POST", "/api/generate", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    import json
                    try:
                        data = json.loads(line)
                        if "response" in data:
                            yield data["response"]
                        if data.get("done", False):
                            break
                    except json.JSONDecodeError:
                        continue
    
    async def health_check(self) -> HealthCheckResult:
        """Check if Ollama is running and model is available."""
        try:
            client = await self._get_client()
            start = asyncio.get_event_loop().time()
            response = await client.get("/api/tags")
            latency_ms = (asyncio.get_event_loop().time() - start) * 1000
            
            if response.status_code == 200:
                data = response.json()
                models = [m["name"] for m in data.get("models", [])]
                model_available = any(
                    self.default_model in m or m.startswith(self.default_model.split(":")[0])
                    for m in models
                )
                return HealthCheckResult(
                    provider=self.provider_name,
                    healthy=model_available,
                    latency_ms=latency_ms,
                    model=self.default_model,
                    error=None if model_available else f"Model {self.default_model} not found. Available: {models}",
                )
            return HealthCheckResult(
                provider=self.provider_name,
                healthy=False,
                latency_ms=latency_ms,
                error=f"Ollama returned status {response.status_code}",
            )
        except Exception as e:
            logger.warning(f"Ollama health check failed: {e}")
            return HealthCheckResult(
                provider=self.provider_name,
                healthy=False,
                error=str(e),
                model=self.default_model,
            )
    
    async def list_models(self) -> list[str]:
        """List available Ollama models."""
        try:
            client = await self._get_client()
            response = await client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception as e:
            logger.error(f"Failed to list Ollama models: {e}")
            return []