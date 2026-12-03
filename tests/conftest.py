"""
pytest configuration and shared fixtures for harness tests.
"""
import pytest
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock


# Mock exceptions that the harness would define
class ToolNotAllowedError(Exception):
    pass


class TimeoutError(Exception):
    pass


class RateLimitError(Exception):
    def __init__(self, message, retry_after=1):
        super().__init__(message)
        self.retry_after = retry_after


class NetworkError(Exception):
    pass


class ResourceExhaustedError(Exception):
    pass


class DatabaseLockedError(Exception):
    pass


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def tmp_path():
    """Temporary directory for test isolation."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def harness(tmp_path):
    """
    Mock harness instance for unit testing.
    Replace with real harness integration in integration tests.
    """
    from unittest.mock import MagicMock, AsyncMock
    
    class MockSession:
        def __init__(self, session_id, workspace_root):
            self.session_id = session_id
            self.workspace_path = workspace_root / session_id
            self.workspace_path.mkdir(parents=True, exist_ok=True)
            self._data = {}
        
        def save(self, data):
            self._data.update(data)
            (self.workspace_path / "state.json").write_text(
                __import__('json').dumps(self._data)
            )
        
        def load(self):
            state_file = self.workspace_path / "state.json"
            if state_file.exists():
                return __import__('json').loads(state_file.read_text())
            return self._data.copy()
        
        def read_file(self, path):
            # Prevent path traversal
            target = (self.workspace_path / path).resolve()
            if not str(target).startswith(str(self.workspace_path.resolve())):
                raise PermissionError("Path traversal blocked")
            return target.read_text()
        
        def write_file(self, path, content):
            target = (self.workspace_path / path).resolve()
            if not str(target).startswith(str(self.workspace_path.resolve())):
                raise PermissionError("Path traversal blocked")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
    
    class MockHarness:
        def __init__(self, workspace_root):
            self.workspace_root = workspace_root
            self._sessions = {}
            # Create a test agent mock with proper attributes
            self.test_agent = MagicMock()
            self.test_agent.name = "test-agent"
            self.test_agent.tools = ["web_search", "calculator"]
            self.test_agent.token_budget = 1000
            self.test_agent.timeout = 30
        
        def create_session(self, session_id):
            if session_id not in self._sessions:
                self._sessions[session_id] = MockSession(session_id, self.workspace_root)
            return self._sessions[session_id]
        
        def load_session(self, session_id):
            # First check in-memory sessions
            if session_id in self._sessions:
                return self._sessions[session_id].load()
            # Then try to load from disk
            session_path = self.workspace_root / session_id / "state.json"
            if session_path.exists():
                import json
                return json.loads(session_path.read_text())
            return {}
        
        def delete_session(self, session_id):
            if session_id in self._sessions:
                import shutil
                shutil.rmtree(self._sessions[session_id].workspace_path, ignore_errors=True)
                del self._sessions[session_id]
        
        def reload_plugins(self):
            pass
        
        async def run_agent(self, agent, prompt, max_tokens=None, token_budget=None):
            budget = token_budget or max_tokens or getattr(agent, 'token_budget', 1000)
            return MagicMock(
                tokens_used=min(budget, 100),
                metadata={},
                truncated=False,
                text="{}"
            )
        
        async def run_agent_safe(self, agent, prompt):
            return {"ok": True, "data": "{}"}
        
        async def run_agent_streaming(self, agent, prompt, token_budget=None):
            class StreamingResult:
                def __init__(self, tokens_used, truncated):
                    self.tokens_used = tokens_used
                    self.truncated = truncated
            return StreamingResult(token_budget or 50, True)
        
        async def run_agent_compat(self, agent, prompt):
            return "{}"
        
        async def run_agent_with_tool(self, agent, tool_name, args):
            """Run agent with a specific tool - enforces allowlist."""
            allowed_tools = getattr(agent, 'tools', [])
            if tool_name not in allowed_tools:
                raise ToolNotAllowedError(f"Tool {tool_name} not in allowlist: {allowed_tools}")
            return await self.call_tool(tool_name, args)
        
        async def call_model(self, *args, **kwargs):
            return '{"result": "ok"}'
        
        def call_model_stream(self, *args, **kwargs):
            return iter(['{"result": "ok"}'])
        
        async def call_tool(self, tool_name, args):
            if tool_name == "web_search":
                return {"results": [{"title": "Test", "url": "http://test.com", "snippet": "test"}]}
            elif tool_name == "calculator":
                return {"result": 42}
            raise ValueError(f"Unknown tool: {tool_name}")
        
        async def call_tool_safe(self, tool_name, args):
            try:
                return await self.call_tool(tool_name, args)
            except Exception as e:
                return {"_tool_error": str(e)}
        
        async def call_tool_with_timeout(self, tool_name, args, timeout=30):
            # Simulate timeout for testing
            if timeout < 1:
                raise TimeoutError(f"Tool {tool_name} timed out after {timeout}s")
            return await self.call_tool(tool_name, args)
        
        async def call_tool_with_retry(self, tool_name, args, max_retries=3):
            for i in range(max_retries):
                try:
                    return await self.call_tool(tool_name, args)
                except Exception:
                    if i == max_retries - 1:
                        raise
                    await asyncio.sleep(0.1 * (i + 1))
        
        async def call_tool_compat(self, tool_name, args):
            # Map deprecated names
            if tool_name == "search":
                tool_name = "web_search"
            return await self.call_tool(tool_name, args)
        
        def parse_agent_output(self, text):
            import json
            text = text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            try:
                return json.loads(text.strip())
            except Exception:
                return {"_parse_error": True, "raw": text}
        
        async def audit_agent_output(self, session_id, agent_id, task_id, original_prompt, agent_output):
            class AuditResult:
                def __init__(self):
                    self.verification_results = [MagicMock(verified=True, source="test")]
                    self.hallucination_result = MagicMock(hallucination_detected=False, details="")
                    self.confidence_result = MagicMock(confidence=0.9, reasoning="")
                    self.status = MagicMock(value="completed")
            return AuditResult()
        
        async def cross_model_check(self, output):
            class CrossModelResult:
                def __init__(self, hallucination_detected, confidence):
                    self.hallucination_detected = hallucination_detected
                    self.confidence = confidence
            return CrossModelResult(False, 0.9)
        
        async def load_session_with_retry(self, session_id, max_retries=3):
            return self.load_session(session_id)
        
        async def save_session_safe(self, session, data):
            session.save(data)
            return {"ok": True}
        
        async def run_pipeline(self, idea, depth="standard"):
            return {"decision": "GO", "confidence": 0.8}
    
    return MockHarness(tmp_path)


# Pytest markers
def pytest_configure(config):
    config.addinivalue_line("markers", "asyncio: mark test as async")
    config.addinivalue_line("markers", "integration: mark as integration test")
    config.addinivalue_line("markers", "slow: mark as slow test")


# Async test support
pytest_plugins = ("pytest_asyncio",)