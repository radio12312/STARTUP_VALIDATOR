"""Unit tests for model router and providers."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import asyncio

from models.schemas import (
    ProviderName,
    TaskType,
    CompletionRequest,
    ModelResponse,
    ProviderConfig,
    RouterConfig,
    HealthCheckResult,
)
from models.providers.local import OllamaProvider
from models.providers.groq import GroqProvider
from models.providers.together import TogetherProvider
from models.providers.openrouter import OpenRouterProvider
from models.router import ModelRouter


class TestProviderConfigs:
    """Test provider configuration loading."""
    
    def test_provider_config_creation(self):
        """Test creating provider configs."""
        config = ProviderConfig(
            enabled=True,
            model="test-model",
            timeout=30,
            max_context=4096,
            temperature=0.5,
        )
        assert config.enabled is True
        assert config.model == "test-model"
        assert config.timeout == 30
    
    def test_router_config_creation(self):
        """Test creating router config."""
        config = RouterConfig(
            fallback_chain=[ProviderName.LOCAL, ProviderName.GROQ],
            routing_rules={"simple_task": {"provider": "local"}},
            retry_attempts=3,
        )
        assert len(config.fallback_chain) == 2
        assert config.retry_attempts == 3


class TestOllamaProvider:
    """Test Ollama local provider."""
    
    @pytest.fixture
    def provider_config(self):
        return ProviderConfig(
            enabled=True,
            model="llama3.1:8b",
            base_url="http://localhost:11434",
            timeout=60,
        )
    
    @pytest.fixture
    def provider(self, provider_config):
        return OllamaProvider(provider_config)
    
    @pytest.mark.asyncio
    async def test_provider_properties(self, provider):
        assert provider.provider_name == ProviderName.LOCAL
        assert provider.default_model == "llama3.1:8b"
    
    @pytest.mark.asyncio
    async def test_health_check_success(self, provider):
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "models": [{"name": "llama3.1:8b"}, {"name": "codellama:7b"}]
        }
        mock_client.get.return_value = mock_response
        mock_client.is_closed = False
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            result = await provider.health_check()
        
        assert result.healthy is True
        assert result.provider == ProviderName.LOCAL
        assert result.model == "llama3.1:8b"
    
    @pytest.mark.asyncio
    async def test_health_check_model_not_found(self, provider):
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"models": [{"name": "other-model"}]}
        mock_client.get.return_value = mock_response
        mock_client.is_closed = False
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            result = await provider.health_check()
        
        assert result.healthy is False
        assert "not found" in result.error
    
    @pytest.mark.asyncio
    async def test_health_check_connection_error(self, provider):
        mock_client = AsyncMock()
        mock_client.get.side_effect = Exception("Connection refused")
        mock_client.is_closed = False
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            result = await provider.health_check()
        
        assert result.healthy is False
        assert "Connection refused" in result.error
    
    @pytest.mark.asyncio
    async def test_complete_success(self, provider):
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "response": "Test response",
            "done": True,
            "prompt_eval_count": 10,
            "eval_count": 20,
        }
        mock_client.post.return_value = mock_response
        mock_client.is_closed = False
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            request = CompletionRequest(prompt="Test prompt")
            response = await provider.complete(request)
        
        assert response.content == "Test response"
        assert response.provider == ProviderName.LOCAL
        assert response.usage["prompt_tokens"] == 10
        assert response.usage["completion_tokens"] == 20
    
    @pytest.mark.asyncio
    async def test_complete_stream(self, provider):
        from unittest.mock import MagicMock
        
        mock_client = AsyncMock()
        mock_stream = AsyncMock()
        
        # Create a proper async iterator
        async def mock_aiter_lines():
            for line in [
                '{"response": "Hello", "done": false}',
                '{"response": " world", "done": false}',
                '{"response": "!", "done": true}',
            ]:
                yield line
        
        mock_stream.aiter_lines = MagicMock(return_value=mock_aiter_lines())
        
        # Properly mock the async context manager
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_stream
        mock_cm.__aexit__.return_value = None
        mock_client.stream = MagicMock(return_value=mock_cm)
        mock_client.is_closed = False
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            request = CompletionRequest(prompt="Test prompt")
            chunks = []
            async for chunk in provider.complete_stream(request):
                chunks.append(chunk)
        
        assert chunks == ["Hello", " world", "!"]


class TestGroqProvider:
    """Test Groq provider."""
    
    @pytest.fixture
    def provider_config(self):
        return ProviderConfig(
            enabled=True,
            model="llama-3.1-70b-versatile",
            api_key="test-key",
            timeout=60,
        )
    
    @pytest.fixture
    def provider(self, provider_config):
        return GroqProvider(provider_config)
    
    @pytest.mark.asyncio
    async def test_provider_properties(self, provider):
        assert provider.provider_name == ProviderName.GROQ
        assert provider.default_model == "llama-3.1-70b-versatile"
    
    @pytest.mark.asyncio
    async def test_complete_success(self, provider):
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Groq response"
        mock_response.choices[0].finish_reason = "stop"
        mock_response.usage = MagicMock()
        mock_response.usage.prompt_tokens = 15
        mock_response.usage.completion_tokens = 25
        mock_response.usage.total_tokens = 40
        
        mock_client.chat.completions.create.return_value = mock_response
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            request = CompletionRequest(prompt="Test prompt")
            response = await provider.complete(request)
        
        assert response.content == "Groq response"
        assert response.provider == ProviderName.GROQ
        assert response.usage["total_tokens"] == 40
    
    @pytest.mark.asyncio
    async def test_complete_no_api_key(self, provider):
        provider.api_key = None
        provider.client = None
        
        with pytest.raises(ValueError, match="GROQ_API_KEY not configured"):
            await provider.complete(CompletionRequest(prompt="Test"))


class TestTogetherProvider:
    """Test Together AI provider."""
    
    @pytest.fixture
    def provider_config(self):
        return ProviderConfig(
            enabled=True,
            model="meta-llama/Llama-3.1-405B-Instruct-Turbo",
            api_key="test-key",
            timeout=120,
        )
    
    @pytest.fixture
    def provider(self, provider_config):
        return TogetherProvider(provider_config)
    
    @pytest.mark.asyncio
    async def test_provider_properties(self, provider):
        assert provider.provider_name == ProviderName.TOGETHER
        assert "405B" in provider.default_model
    
    @pytest.mark.asyncio
    async def test_complete_success(self, provider):
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Together response"
        mock_response.choices[0].finish_reason = "stop"
        mock_response.usage = MagicMock()
        mock_response.usage.prompt_tokens = 100
        mock_response.usage.completion_tokens = 200
        mock_response.usage.total_tokens = 300
        
        mock_client.chat.completions.create.return_value = mock_response
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            request = CompletionRequest(prompt="Test prompt")
            response = await provider.complete(request)
        
        assert response.content == "Together response"
        assert response.provider == ProviderName.TOGETHER
        assert response.usage["total_tokens"] == 300


class TestOpenRouterProvider:
    """Test OpenRouter provider."""
    
    @pytest.fixture
    def provider_config(self):
        return ProviderConfig(
            enabled=True,
            model="auto",
            api_key="test-key",
            timeout=120,
        )
    
    @pytest.fixture
    def provider(self, provider_config):
        return OpenRouterProvider(provider_config)
    
    @pytest.mark.asyncio
    async def test_provider_properties(self, provider):
        assert provider.provider_name == ProviderName.OPENROUTER
        assert provider.default_model == "auto"
    
    @pytest.mark.asyncio
    async def test_complete_success(self, provider):
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "OpenRouter response"
        mock_response.choices[0].finish_reason = "stop"
        mock_response.usage = MagicMock()
        mock_response.usage.prompt_tokens = 50
        mock_response.usage.completion_tokens = 100
        mock_response.usage.total_tokens = 150
        mock_response.model = "anthropic/claude-3.5-sonnet"
        
        mock_client.chat.completions.create.return_value = mock_response
        
        with patch.object(provider, '_get_client', return_value=mock_client):
            request = CompletionRequest(prompt="Test prompt")
            response = await provider.complete(request)
        
        assert response.content == "OpenRouter response"
        assert response.provider == ProviderName.OPENROUTER
        assert response.metadata["model"] == "anthropic/claude-3.5-sonnet"


class TestModelRouter:
    """Test ModelRouter with fallback chain."""
    
    @pytest.fixture
    def provider_configs(self):
        return {
            ProviderName.LOCAL: ProviderConfig(
                enabled=True, model="llama3.1:8b", base_url="http://localhost:11434"
            ),
            ProviderName.GROQ: ProviderConfig(
                enabled=True, model="llama-3.1-70b-versatile", api_key="test-key"
            ),
            ProviderName.TOGETHER: ProviderConfig(
                enabled=True, model="meta-llama/Llama-3.1-405B-Instruct-Turbo", api_key="test-key"
            ),
            ProviderName.OPENROUTER: ProviderConfig(
                enabled=True, model="auto", api_key="test-key"
            ),
        }
    
    @pytest.fixture
    def router_config(self):
        return RouterConfig(
            fallback_chain=[
                ProviderName.LOCAL,
                ProviderName.GROQ,
                ProviderName.TOGETHER,
                ProviderName.OPENROUTER,
            ],
            routing_rules={
                "simple_task": {"max_context": 4096, "provider": "local", "model": "llama3.1:8b"},
                "reasoning_task": {"provider": "groq", "model": "llama-3.1-70b-versatile"},
                "complex_task": {"min_context": 32768, "provider": "together", "model": "meta-llama/Llama-3.1-405B-Instruct-Turbo"},
                "fallback": {"provider": "openrouter", "model": "auto"},
            },
        )
    
    @pytest.fixture
    def router(self, provider_configs, router_config):
        with patch('models.router.OllamaProvider'), \
             patch('models.router.GroqProvider'), \
             patch('models.router.TogetherProvider'), \
             patch('models.router.OpenRouterProvider'):
            router = ModelRouter(provider_configs, router_config)
            return router
    
    def test_determine_task_type_simple(self, router):
        request = CompletionRequest(prompt="Hi")  # Very short
        task_type = router.determine_task_type(request)
        assert task_type == TaskType.SIMPLE
    
    def test_determine_task_type_complex(self, router):
        # Create a very long prompt
        long_prompt = "x" * 200000  # ~50k tokens
        request = CompletionRequest(prompt=long_prompt, max_tokens=10000)
        task_type = router.determine_task_type(request)
        assert task_type == TaskType.COMPLEX
    
    def test_determine_task_type_reasoning(self, router):
        # Medium prompt
        medium_prompt = "x" * 20000  # ~5k tokens
        request = CompletionRequest(prompt=medium_prompt)
        task_type = router.determine_task_type(request)
        assert task_type == TaskType.REASONING
    
    def test_select_provider_preferred(self, router):
        router.providers = {
            ProviderName.LOCAL: MagicMock(),
            ProviderName.GROQ: MagicMock(),
        }
        provider = router.select_provider(TaskType.SIMPLE, ProviderName.GROQ)
        assert provider == ProviderName.GROQ
    
    def test_select_provider_fallback(self, router):
        router.providers = {
            ProviderName.GROQ: MagicMock(),
            ProviderName.TOGETHER: MagicMock(),
        }
        # Local not available, should fall back to groq for simple task
        provider = router.select_provider(TaskType.SIMPLE, None)
        assert provider == ProviderName.GROQ
    
    def test_select_model_by_task_type(self, router):
        router.providers = {
            ProviderName.LOCAL: MagicMock(default_model="llama3.1:8b"),
            ProviderName.GROQ: MagicMock(default_model="llama-3.1-70b-versatile"),
            ProviderName.TOGETHER: MagicMock(default_model="meta-llama/Llama-3.1-405B-Instruct-Turbo"),
        }
        
        model = router.select_model(ProviderName.LOCAL, TaskType.SIMPLE)
        assert model == "llama3.1:8b"
        
        model = router.select_model(ProviderName.GROQ, TaskType.REASONING)
        assert model == "llama-3.1-70b-versatile"
        
        model = router.select_model(ProviderName.TOGETHER, TaskType.COMPLEX)
        assert "405B" in model
    
    @pytest.mark.asyncio
    async def test_complete_with_fallback(self, router):
        # Mock providers
        local_provider = AsyncMock()
        local_provider.complete.side_effect = Exception("Local failed")
        
        groq_provider = AsyncMock()
        groq_response = ModelResponse(
            content="Groq success",
            model="llama-3.1-70b-versatile",
            provider=ProviderName.GROQ,
            usage={"total_tokens": 50},
        )
        groq_provider.complete.return_value = groq_response
        
        router.providers = {
            ProviderName.LOCAL: local_provider,
            ProviderName.GROQ: groq_provider,
        }
        
        request = CompletionRequest(prompt="Test prompt")
        response = await router.complete(request)
        
        assert response.content == "Groq success"
        assert response.provider == ProviderName.GROQ
        assert "local" in response.metadata["tried_providers"]
        assert "groq" in response.metadata["tried_providers"]
    
    @pytest.mark.asyncio
    async def test_complete_all_fail(self, router):
        local_provider = AsyncMock()
        local_provider.complete.side_effect = Exception("Local failed")
        
        groq_provider = AsyncMock()
        groq_provider.complete.side_effect = Exception("Groq failed")
        
        router.providers = {
            ProviderName.LOCAL: local_provider,
            ProviderName.GROQ: groq_provider,
        }
        
        request = CompletionRequest(prompt="Test prompt")
        
        with pytest.raises(RuntimeError, match="All providers failed"):
            await router.complete(request)
    
    @pytest.mark.asyncio
    async def test_health_check_all(self, router):
        local_provider = AsyncMock()
        local_provider.health_check.return_value = HealthCheckResult(
            provider=ProviderName.LOCAL, healthy=True, latency_ms=100
        )
        
        groq_provider = AsyncMock()
        groq_provider.health_check.return_value = HealthCheckResult(
            provider=ProviderName.GROQ, healthy=False, error="API down"
        )
        
        router.providers = {
            ProviderName.LOCAL: local_provider,
            ProviderName.GROQ: groq_provider,
        }
        
        results = await router.health_check_all()
        
        assert results[ProviderName.LOCAL].healthy is True
        assert results[ProviderName.GROQ].healthy is False
    
    def test_get_token_usage(self, router):
        local_provider = MagicMock()
        local_provider.get_token_usage.return_value = {
            "llama3.1:8b": MagicMock(total_tokens=100)
        }
        
        groq_provider = MagicMock()
        groq_provider.get_token_usage.return_value = {
            "llama-3.1-70b-versatile": MagicMock(total_tokens=200)
        }
        
        router.providers = {
            ProviderName.LOCAL: local_provider,
            ProviderName.GROQ: groq_provider,
        }
        
        usage = router.get_token_usage()
        assert "local" in usage
        assert "groq" in usage


class TestTokenTracking:
    """Test token usage tracking across providers."""
    
    @pytest.mark.asyncio
    async def test_token_tracking_local(self):
        config = ProviderConfig(enabled=True, model="test", base_url="http://test")
        provider = OllamaProvider(config)
        
        usage = provider.get_token_usage()
        assert usage == {}
        
        # Track some usage
        provider._track_usage("test-model", {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30})
        
        usage = provider.get_token_usage("test-model")
        assert usage["test-model"].total_tokens == 30
        assert usage["test-model"].provider == ProviderName.LOCAL
    
    @pytest.mark.asyncio
    async def test_token_tracking_reset(self):
        config = ProviderConfig(enabled=True, model="test", base_url="http://test")
        provider = OllamaProvider(config)
        
        provider._track_usage("test-model", {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30})
        provider.reset_token_usage()
        
        usage = provider.get_token_usage()
        assert usage == {}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])