"""Pytest configuration and fixtures."""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_httpx_client():
    """Mock httpx client for Ollama tests."""
    client = AsyncMock()
    client.is_closed = False
    return client


@pytest.fixture
def mock_openai_client():
    """Mock OpenAI-compatible client for Groq/Together/OpenRouter tests."""
    client = AsyncMock()
    return client