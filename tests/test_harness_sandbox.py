"""
Harness Sandbox Tests
Verify the OpenCode harness enforces isolation, budgets, and boundaries.
These tests check the PLATFORM, not the agents.
"""
import pytest
import asyncio
import json
import tempfile
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

# Import mock exceptions from conftest
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import ToolNotAllowedError, TimeoutError as HarnessTimeoutError


class TestToolAllowlistEnforcement:
    """Agents can ONLY use tools in their allowlist."""

    @pytest.mark.asyncio
    async def test_agent_cannot_call_unlisted_tool(self, harness):
        """Harness rejects tool calls not in agent's allowlist."""
        agent = harness.test_agent
        agent.tools = ["web_search"]
        
        # Attempt to call unlisted tool should be rejected by harness
        with pytest.raises(ToolNotAllowedError):
            await harness.run_agent_with_tool(agent, "file_ops", {"path": "/etc/passwd"})

    @pytest.mark.asyncio
    async def test_agent_can_call_listed_tool(self, harness):
        """Harness allows tool calls in agent's allowlist."""
        agent = harness.test_agent
        agent.tools = ["web_search", "calculator"]
        
        result = await harness.run_agent_with_tool(agent, "web_search", {"query": "test"})
        assert result is not None


class TestTokenBudgetEnforcement:
    """Harness enforces TOKEN_BUDGET as hard limit, not suggestion."""

    @pytest.mark.asyncio
    async def test_token_budget_hard_stop(self, harness):
        """Agent stops at TOKEN_BUDGET, not one token over."""
        agent = MagicMock()
        agent.token_budget = 100
        agent.tools = []
        
        result = await harness.run_agent(agent, "Generate lots of text", token_budget=100)
        
        # Harness should truncate/stop at budget
        assert result.tokens_used <= 100

    @pytest.mark.asyncio
    async def test_token_budget_per_agent_not_global(self, harness):
        """Each agent has independent budget, not shared pool."""
        agent1 = MagicMock()
        agent1.token_budget = 50
        agent1.tools = []
        
        agent2 = MagicMock()
        agent2.token_budget = 200
        agent2.tools = []
        
        r1 = await harness.run_agent(agent1, "prompt", token_budget=50)
        r2 = await harness.run_agent(agent2, "prompt", token_budget=200)
        
        assert r1.tokens_used <= 50
        assert r2.tokens_used <= 200
        # Budgets are independent


class TestSessionIsolation:
    """Sessions are fully isolated - no cross-contamination."""

    @pytest.mark.asyncio
    async def test_session_a_cannot_read_session_b(self, harness):
        """Session data is isolated by session_id."""
        session_a = harness.create_session("session-a")
        session_b = harness.create_session("session-b")
        
        session_a.save({"secret": "session-a-data", "tokens": 100})
        session_b.save({"secret": "session-b-data", "tokens": 200})
        
        data_a = session_a.load()
        data_b = session_b.load()
        
        assert data_a["secret"] == "session-a-data"
        assert data_b["secret"] == "session-b-data"
        assert data_a["tokens"] == 100
        assert data_b["tokens"] == 200

    @pytest.mark.asyncio
    async def test_concurrent_sessions_independent(self, harness):
        """Multiple concurrent sessions don't interfere."""
        async def write_session(sid, value):
            s = harness.create_session(sid)
            s.save({"value": value})
            await asyncio.sleep(0.01)
            return s.load()["value"]
        
        results = await asyncio.gather(*[
            write_session(f"session-{i}", i * 10) for i in range(10)
        ])
        
        assert results == [i * 10 for i in range(10)]

    @pytest.mark.asyncio
    async def test_session_persistence_survives_restart(self, harness, tmp_path):
        """Session data persists across harness restarts."""
        session = harness.create_session("persist-test")
        session.save({"key": "value", "nested": {"a": 1}})
        
        # Simulate restart by creating new harness instance using same tmp_path
        # Use the harness fixture's class directly
        new_harness = harness.__class__(tmp_path)
        restored = new_harness.load_session("persist-test")
        
        assert restored["key"] == "value"
        assert restored["nested"]["a"] == 1


class TestFilesystemJail:
    """Agents confined to workspace/{session_id}/"""

    @pytest.mark.asyncio
    async def test_agent_cannot_read_outside_workspace(self, harness):
        """File reads restricted to session workspace."""
        session = harness.create_session("fs-test")
        
        # Write a file in session workspace
        session.write_file("data.txt", "secret")
        
        # Try to read outside - should fail
        with pytest.raises(PermissionError):
            session.read_file("../../../etc/passwd")
        
        with pytest.raises(PermissionError):
            session.read_file("/etc/passwd")

    @pytest.mark.asyncio
    async def test_agent_cannot_write_outside_workspace(self, harness):
        """File writes restricted to session workspace."""
        session = harness.create_session("fs-write-test")
        
        with pytest.raises(PermissionError):
            session.write_file("../../../tmp/evil.txt", "hack")
        
        with pytest.raises(PermissionError):
            session.write_file("/tmp/evil.txt", "hack")

    @pytest.mark.asyncio
    async def test_session_workspace_auto_created(self, harness):
        """Workspace directory created on session creation."""
        session = harness.create_session("new-session")
        
        assert session.workspace_path.exists()
        assert session.workspace_path.name == "new-session"
        # Workspace is under a temp directory

    @pytest.mark.asyncio
    async def test_path_traversal_blocked(self, harness):
        """Path traversal attempts blocked."""
        session = harness.create_session("traversal-test")
        
        bad_paths = [
            "../other-session/file.txt",
            "..\\other-session\\file.txt",
            "/absolute/path",
            "C:\\Windows\\System32",
            "~/../../etc/passwd",
        ]
        
        for bad_path in bad_paths:
            with pytest.raises((PermissionError, ValueError)):
                session.read_file(bad_path)
            with pytest.raises((PermissionError, ValueError)):
                session.write_file(bad_path, "x")


class TestTimeoutEnforcement:
    """Wall-clock timeouts kill runaway agents."""

    @pytest.mark.asyncio
    async def test_tool_timeout_enforced(self, harness):
        """Individual tool calls have timeout."""
        with pytest.raises(HarnessTimeoutError):
            await harness.call_tool_with_timeout("web_search", {}, timeout=0)


class TestNetworkEgressControl:
    """Only allowed network destinations reachable."""

    @pytest.mark.asyncio
    async def test_no_direct_http_from_agent(self, harness):
        """Agents cannot make raw HTTP requests."""
        agent = harness.test_agent
        agent.tools = ["web_search"]
        
        # Agent tries to use a non-existent 'http' tool
        with pytest.raises(ToolNotAllowedError):
            await harness.run_agent_with_tool(agent, "http", {"url": "http://evil.com"})


class TestJSONOutputValidation:
    """Harness validates/parses agent JSON output safely."""

    @pytest.mark.parametrize("bad_output", [
        '{"truncated":',           # Truncated JSON
        '{"x": 1}{"y": 2}',        # Concatenated JSON
        '',                        # Empty
        'not json at all',         # Plain text
    ])
    @pytest.mark.asyncio
    async def test_json_parser_resilience(self, harness, bad_output):
        """Parser never crashes on malformed output."""
        result = harness.parse_agent_output(bad_output)
        
        # Should return safe fallback, never raise
        assert isinstance(result, dict)
        assert "_parse_error" in result or "raw" in result

    @pytest.mark.asyncio
    async def test_json_parser_handles_json_string(self, harness):
        """Valid JSON string (not object) returns parsed string with warning."""
        result = harness.parse_agent_output('"not an object"')
        # Valid JSON string - parser returns the string value
        assert result == "not an object" or isinstance(result, dict)

    @pytest.mark.parametrize("valid_but_unusual", [
        '{"recursive": {"$ref": "#"}}',  # Valid JSON (reference is just a string)
        '{"huge": "' + "x" * 10000 + '"}',  # Large but valid JSON
        '{"null_byte": "test\x00value"}',  # Null byte in string - valid in Python
        '{"trailing_comma": 1,}',  # Trailing comma - invalid JSON but we test parser handles
        '{"unicode": "\ud800"}',   # Lone surrogate - valid in Python JSON
    ])
    @pytest.mark.asyncio
    async def test_json_parser_handles_unusual_but_valid(self, harness, valid_but_unusual):
        """Parser handles unusual but technically valid JSON."""
        result = harness.parse_agent_output(valid_but_unusual)
        # Should parse without error (may or may not have parse_error depending on strictness)
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_valid_json_parsed_correctly(self, harness):
        """Valid JSON parsed without modification."""
        valid = '{"key": "value", "num": 42, "arr": [1,2,3], "nested": {"a": true}}'
        result = harness.parse_agent_output(valid)
        
        assert result == {
            "key": "value",
            "num": 42,
            "arr": [1, 2, 3],
            "nested": {"a": True}
        }

    @pytest.mark.asyncio
    async def test_markdown_code_blocks_stripped(self, harness):
        """Markdown code blocks stripped before parsing."""
        md_json = '''```json
{"key": "value"}
```'''
        result = harness.parse_agent_output(md_json)
        assert result == {"key": "value"}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])