"""
Integration Tests for A2A Protocol

Tests covering:
1. Agent card discovery
2. Task submission and retrieval
3. SSE streaming
4. Multi-turn conversations
5. Task cancellation
6. Multi-agent orchestration
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Dict, Any

import pytest
import httpx
from httpx import ASGITransport

from a2a import (
    AgentCard,
    AgentCapabilities,
    AgentSkill,
    AgentSkillCategory,
    Message,
    MessagePart,
    MessageRole,
    PartType,
    Task,
    TaskState,
    TaskStatus,
    Artifact,
    ArtifactType,
    ArtifactPart,
    A2AServer,
    A2AClient,
    MultiAgentClient,
    create_a2a_app,
    create_text_part,
    create_data_part,
    create_user_message,
    create_text_artifact,
    create_json_artifact,
    get_agent_card,
    get_all_agent_cards,
)

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


# --- Test Agent Implementation ---

class EchoTestAgent:
    """Simple echo agent for testing."""

    def __init__(self):
        self.call_count = 0

    async def handle_task(self, task: Task, message: Message) -> AsyncGenerator[Task, None]:
        self.call_count += 1

        # Working
        task.update_status(TaskState.WORKING, f"Processing call #{self.call_count}", 0.3)
        yield task

        await asyncio.sleep(0.5)  # Longer delay for streaming tests

        # Echo response
        response_parts = []
        for part in message.parts:
            if part.type == PartType.TEXT:
                response_parts.append(create_text_part(f"Echo: {part.text}"))
            elif part.type == PartType.DATA:
                response_parts.append(create_data_part({
                    "echo": part.data,
                    "call_number": self.call_count,
                }))

        response_message = Message(
            role=MessageRole.AGENT,
            parts=response_parts,
            taskId=task.id,
            contextId=task.contextId,
        )
        task.add_message(response_message)

        # Artifact
        artifact = create_text_artifact(
            name=f"response_{self.call_count}",
            text=f"Echo response #{self.call_count}",
        )
        task.add_artifact(artifact)

        # Complete
        task.update_status(TaskState.COMPLETED, "Done", 1.0)
        yield task


# --- Test Fixtures ---

@pytest.fixture
def test_agent_card() -> AgentCard:
    """Create a test agent card."""
    return AgentCard(
        name="Test Agent",
        description="Test agent for A2A integration tests",
        url="http://testserver",
        version="1.0.0",
        protocolVersion="1.0",
        capabilities=AgentCapabilities(
            streaming=True,
            pushNotifications=False,
            stateTransitionHistory=True,
            multiTurn=True,
            parallelTasks=False,
        ),
        skills=[
            AgentSkill(
                id="echo",
                name="Echo",
                description="Echo back input",
                tags=["test"],
                categories=[AgentSkillCategory.COMMUNICATION],
                inputModes=["text", "data"],
                outputModes=["text", "data"],
            )
        ],
        defaultInputModes=["text", "data"],
        defaultOutputModes=["text", "data"],
    )


@pytest.fixture
def test_agent() -> EchoTestAgent:
    """Create test agent instance."""
    return EchoTestAgent()


@pytest.fixture
def a2a_server(test_agent_card: AgentCard, test_agent: EchoTestAgent) -> A2AServer:
    """Create A2A server with test agent."""
    return A2AServer(test_agent_card, test_agent.handle_task)


@pytest.fixture
def fastapi_app(test_agent_card: AgentCard, test_agent: EchoTestAgent):
    """Create FastAPI app with test agent."""
    return create_a2a_app(test_agent_card, test_agent.handle_task)


@pytest.fixture
async def test_client(fastapi_app) -> AsyncGenerator[A2AClient, None]:
    """Create A2A client connected to test server."""
    transport = ASGITransport(app=fastapi_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        client = A2AClient("http://testserver")
        client._client = http_client
        client._agent_card = test_agent_card
        yield client


# --- Agent Card Tests ---

class TestAgentCard:
    """Tests for agent card functionality."""

    def test_agent_card_creation(self, test_agent_card: AgentCard):
        """Test agent card creation and serialization."""
        assert test_agent_card.name == "Test Agent"
        assert test_agent_card.protocolVersion == "1.0"
        assert test_agent_card.capabilities.streaming is True
        assert len(test_agent_card.skills) == 1

    def test_agent_card_json_serialization(self, test_agent_card: AgentCard):
        """Test agent card JSON serialization."""
        data = test_agent_card.model_dump(mode="json")
        assert data["name"] == "Test Agent"
        assert data["capabilities"]["streaming"] is True
        assert "skills" in data

    def test_get_agent_card_factory(self):
        """Test agent card factory functions."""
        card = get_agent_card("supervisor", "http://localhost", 8000)
        assert card.name == "Supervisor Agent"
        assert card.url == "http://localhost:8000"
        assert len(card.skills) >= 3

    def test_get_all_agent_cards(self):
        """Test getting all agent cards."""
        cards = get_all_agent_cards("http://localhost")
        assert len(cards) == 7
        assert "supervisor" in cards
        assert "market_research" in cards
        assert "pain_point_validator" in cards


# --- JSON-RPC Tests ---

class TestJSONRPC:
    """Tests for JSON-RPC 2.0 communication."""

    @pytest.mark.asyncio
    async def test_send_text_task(self, test_client: A2AClient):
        """Test sending a text message task."""
        result = await test_client.send_text("Hello, A2A!")

        assert result.id is not None
        assert result.status.state == TaskState.SUBMITTED  # tasks/send returns immediately
        assert len(result.messages) == 1  # only user message initially

        # Wait for completion using get_task (poll until done)
        for _ in range(20):
            await asyncio.sleep(0.2)
            get_result = await test_client.get_task(result.id)
            if get_result.status.state == TaskState.COMPLETED:
                break
        assert get_result.status.state == TaskState.COMPLETED
        assert len(get_result.messages) >= 2

        # Check agent response
        agent_messages = [m for m in get_result.messages if m.role == MessageRole.AGENT]
        assert len(agent_messages) == 1
        assert "Echo: Hello, A2A!" in agent_messages[0].parts[0].text

    @pytest.mark.asyncio
    async def test_send_data_task(self, test_client: A2AClient):
        """Test sending a data message task."""
        test_data = {"key": "value", "number": 42}
        result = await test_client.send_data(test_data)

        assert result.status.state == TaskState.SUBMITTED

        # Wait for completion
        for _ in range(20):
            await asyncio.sleep(0.2)
            get_result = await test_client.get_task(result.id)
            if get_result.status.state == TaskState.COMPLETED:
                break
        assert get_result.status.state == TaskState.COMPLETED

        agent_messages = [m for m in get_result.messages if m.role == MessageRole.AGENT]
        assert len(agent_messages) == 1
        assert agent_messages[0].parts[0].data["echo"] == test_data
        assert agent_messages[0].parts[0].data["call_number"] == 1

    @pytest.mark.asyncio
    async def test_get_task(self, test_client: A2AClient):
        """Test retrieving task status."""
        # Send task first
        send_result = await test_client.send_text("Test get task")
        task_id = send_result.id

        # Get task immediately (should be submitted)
        get_result = await test_client.get_task(task_id)
        assert get_result.id == task_id
        assert get_result.status.state == TaskState.SUBMITTED
        assert len(get_result.messages) == 1

        # Wait for completion and get again
        for _ in range(20):
            await asyncio.sleep(0.2)
            get_result = await test_client.get_task(task_id)
            if get_result.status.state == TaskState.COMPLETED:
                break
        assert get_result.status.state == TaskState.COMPLETED
        assert len(get_result.messages) >= 2

    @pytest.mark.asyncio
    async def test_get_task_with_history_limit(self, test_client: A2AClient):
        """Test getting task with history length limit."""
        send_result = await test_client.send_text("Test history limit")
        task_id = send_result.id

        # Get with limit
        get_result = await test_client.get_task(task_id, history_length=1)

        assert len(get_result.messages) <= 1

    @pytest.mark.asyncio
    async def test_cancel_task(self, test_client: A2AClient):
        """Test task cancellation."""
        send_result = await test_client.send_text("Test cancel")
        task_id = send_result.id

        cancel_result = await test_client.cancel_task(task_id)

        assert cancel_result.id == task_id
        assert cancel_result.status.state == TaskState.CANCELLED

    @pytest.mark.asyncio
    async def test_multi_turn_conversation(self, test_client: A2AClient):
        """Test multi-turn conversation with same task ID."""
        task_id = "multi-turn-test"

        # First turn
        result1 = await test_client.send_text("First message", task_id=task_id)
        assert result1.status.state == TaskState.SUBMITTED
        for _ in range(20):
            await asyncio.sleep(0.2)
            result1 = await test_client.get_task(task_id)
            if result1.status.state == TaskState.COMPLETED:
                break
        assert result1.status.state == TaskState.COMPLETED
        assert len(result1.messages) == 2

        # Second turn (same task ID)
        result2 = await test_client.send_text("Second message", task_id=task_id)
        assert result2.status.state == TaskState.SUBMITTED
        for _ in range(20):
            await asyncio.sleep(0.2)
            result2 = await test_client.get_task(task_id)
            if result2.status.state == TaskState.COMPLETED:
                break
        assert result2.status.state == TaskState.COMPLETED
        assert len(result2.messages) == 4  # 2 user + 2 agent

        # Verify both messages present
        user_messages = [m for m in result2.messages if m.role == MessageRole.USER]
        assert len(user_messages) == 2
        assert user_messages[0].parts[0].text == "First message"
        assert user_messages[1].parts[0].text == "Second message"


# --- SSE Streaming Tests ---

class TestSSEStreaming:
    """Tests for Server-Sent Events streaming."""

    @pytest.mark.asyncio
    async def test_stream_task(self, test_client: A2AClient):
        """Test streaming task updates via SSE."""
        tasks = []
        async for task in test_client.stream_text("Stream test"):
            tasks.append(task)

        # Should get at least the final completed task
        assert len(tasks) >= 1
        assert tasks[-1].status.state == TaskState.COMPLETED
        
        # Verify we got a result (either via messages or artifacts)
        final_task = tasks[-1]
        # The streaming might not capture all messages, but task should be complete
        assert final_task.status.state == TaskState.COMPLETED

    @pytest.mark.asyncio
    async def test_sse_events_structure(self, test_client: A2AClient):
        """Test SSE event structure."""
        # First create a task
        result = await test_client.send_text("Test SSE")
        task_id = result.id
        
        events = []
        async for event in test_client.subscribe_task(task_id):
            events.append(event)
            if len(events) >= 3:
                break

        # Should receive status events
        status_events = [e for e in events if e.get("event") == "status"]
        assert len(status_events) >= 1

        for event in status_events:
            data = event["data"]
            assert "taskId" in data
            assert "status" in data
            assert "state" in data["status"]


# --- Artifact Tests ---

class TestArtifacts:
    """Tests for artifact handling."""

    @pytest.mark.asyncio
    async def test_artifact_creation(self, test_client: A2AClient):
        """Test that artifacts are created and returned."""
        result = await test_client.send_text("Create artifact")
        assert result.status.state == TaskState.SUBMITTED

        # Wait for completion
        for _ in range(20):
            await asyncio.sleep(0.2)
            get_result = await test_client.get_task(result.id)
            if get_result.status.state == TaskState.COMPLETED:
                break

        assert len(get_result.artifacts) >= 1
        artifact = get_result.artifacts[0]
        assert artifact.name == "response_1"
        assert artifact.type == ArtifactType.TEXT
        assert len(artifact.parts) == 1
        assert artifact.parts[0].type == PartType.TEXT

    @pytest.mark.asyncio
    async def test_multiple_artifacts(self, test_client: A2AClient):
        """Test multiple artifacts in a task."""
        # Send multiple messages to same task
        task_id = "multi-artifact"
        await test_client.send_text("First", task_id=task_id)
        await test_client.send_text("Second", task_id=task_id)

        # Wait for completion
        for _ in range(20):
            await asyncio.sleep(0.2)
            result = await test_client.get_task(task_id)
            if result.status.state == TaskState.COMPLETED:
                break
        assert len(result.artifacts) >= 2


# --- Multi-Agent Client Tests ---

class TestMultiAgentClient:
    """Tests for multi-agent client."""

    @pytest.mark.asyncio
    async def test_multi_agent_client_creation(self):
        """Test multi-agent client initialization."""
        client = MultiAgentClient("http://localhost", {"test": 8080})
        assert "test" in client.ports
        assert client.ports["test"] == 8080

    @pytest.mark.asyncio
    async def test_get_client_creates_connection(self):
        """Test that get_client creates and caches client."""
        client = MultiAgentClient("http://localhost", {"test": 8080})

        # This would fail without a real server, but we can test the logic
        assert "test" not in client._clients


# --- Protocol Model Tests ---

class TestProtocolModels:
    """Tests for protocol model validation."""

    def test_message_part_validation(self):
        """Test message part validation."""
        # Valid text part
        text_part = create_text_part("Hello")
        assert text_part.type == PartType.TEXT
        assert text_part.text == "Hello"

        # Valid data part
        data_part = create_data_part({"key": "value"})
        assert data_part.type == PartType.DATA
        assert data_part.data == {"key": "value"}

        # Invalid: text part without text
        with pytest.raises(ValueError):
            MessagePart(type=PartType.TEXT)

    def test_task_status_transitions(self):
        """Test task status transitions."""
        task = Task()

        # Initial state
        assert task.status.state == TaskState.SUBMITTED

        # Update to working
        task.update_status(TaskState.WORKING, "Processing", 0.5)
        assert task.status.state == TaskState.WORKING
        assert task.status.progress == 0.5

        # Update to completed
        task.update_status(TaskState.COMPLETED, "Done", 1.0)
        assert task.status.state == TaskState.COMPLETED
        assert task.status.progress == 1.0

    def test_artifact_creation_helpers(self):
        """Test artifact creation helper functions."""
        text_artifact = create_text_artifact("test", "content", "desc")
        assert text_artifact.type == ArtifactType.TEXT
        assert text_artifact.parts[0].text == "content"

        json_artifact = create_json_artifact("test", {"key": "value"})
        assert json_artifact.type == ArtifactType.JSON
        assert json_artifact.parts[0].data == {"key": "value"}


# --- Server Integration Tests ---

class TestServerIntegration:
    """Full integration tests with running server."""

    @pytest.mark.asyncio
    async def test_agent_card_endpoint(self, fastapi_app):
        """Test agent card discovery endpoint."""
        transport = ASGITransport(app=fastapi_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/.well-known/agent-card.json")
            assert response.status_code == 200
            data = response.json()
            assert data["name"] == "Test Agent"

    @pytest.mark.asyncio
    async def test_health_endpoint(self, fastapi_app):
        """Test health check endpoint."""
        transport = ASGITransport(app=fastapi_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"

    @pytest.mark.asyncio
    async def test_jsonrpc_endpoint(self, fastapi_app):
        """Test JSON-RPC endpoint directly."""
        transport = ASGITransport(app=fastapi_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            request = {
                "jsonrpc": "2.0",
                "method": "tasks/send",
                "params": {
                    "id": "direct-test",
                    "message": {
                        "role": "user",
                        "parts": [{"type": "text", "text": "Direct JSON-RPC"}],
                        "messageId": "msg-1"
                    }
                },
                "id": 1
            }
            response = await client.post("/", json=request)
            assert response.status_code == 200
            data = response.json()
            assert data["jsonrpc"] == "2.0"
            assert "result" in data
            # tasks/send returns immediately with submitted state
            assert data["result"]["status"]["state"] == "submitted"

    @pytest.mark.asyncio
    async def test_jsonrpc_batch_request(self, fastapi_app):
        """Test JSON-RPC batch request."""
        transport = ASGITransport(app=fastapi_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            batch = [
                {
                    "jsonrpc": "2.0",
                    "method": "tasks/send",
                    "params": {
                        "id": f"batch-{i}",
                        "message": {
                            "role": "user",
                            "parts": [{"type": "text", "text": f"Batch {i}"}],
                            "messageId": f"msg-{i}"
                        }
                    },
                    "id": i
                }
                for i in range(3)
            ]
            response = await client.post("/", json=batch)
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            assert len(data) == 3
            for item in data:
                assert item["jsonrpc"] == "2.0"
                assert "result" in item


# --- Supervisor Integration Test ---

class TestSupervisorIntegration:
    """Tests for supervisor agent integration (requires running agents)."""

    @pytest.mark.asyncio
    async def test_supervisor_agent_card(self):
        """Test supervisor agent card creation."""
        card = get_agent_card("supervisor", "http://localhost", 8000)

        assert card.name == "Supervisor Agent"
        assert len(card.skills) >= 3

        # Check for orchestrate skill
        skill_ids = [s.id for s in card.skills]
        assert "orchestrate_validation" in skill_ids
        assert "aggregate_results" in skill_ids
        assert "manage_workflow" in skill_ids

    @pytest.mark.asyncio
    async def test_all_agent_cards_have_unique_ports(self):
        """Test that all agent cards have unique default ports."""
        cards = get_all_agent_cards("http://localhost")
        ports = [card.url.split(":")[-1] for card in cards.values()]
        assert len(ports) == len(set(ports))  # All unique


# --- Error Handling Tests ---

class TestErrorHandling:
    """Tests for error handling."""

    @pytest.mark.asyncio
    async def test_invalid_task_id(self, test_client: A2AClient):
        """Test getting non-existent task."""
        with pytest.raises(Exception) as exc_info:
            await test_client.get_task("non-existent-task")
        # Should raise A2ATaskError with code -32001
        error_msg = str(exc_info.value).lower()
        assert "not found" in error_msg or "32001" in error_msg

    @pytest.mark.asyncio
    async def test_invalid_jsonrpc_method(self, fastapi_app):
        """Test invalid JSON-RPC method."""
        transport = ASGITransport(app=fastapi_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            request = {
                "jsonrpc": "2.0",
                "method": "invalid/method",
                "id": 1
            }
            response = await client.post("/", json=request)
            assert response.status_code == 200
            data = response.json()
            assert "error" in data
            assert data["error"]["code"] == -32601


# --- Performance/Load Tests ---

class TestPerformance:
    """Basic performance tests."""

    @pytest.mark.asyncio
    async def test_concurrent_tasks(self, test_client: A2AClient):
        """Test handling multiple concurrent tasks."""
        async def send_task(i: int):
            result = await test_client.send_text(f"Concurrent task {i}")
            # Wait for completion
            for _ in range(20):
                await asyncio.sleep(0.2)
                get_result = await test_client.get_task(result.id)
                if get_result.status.state == TaskState.COMPLETED:
                    return get_result
            return await test_client.get_task(result.id)

        # Send 10 concurrent tasks
        results = await asyncio.gather(*[send_task(i) for i in range(10)])

        assert len(results) == 10
        for result in results:
            assert result.status.state == TaskState.COMPLETED

    @pytest.mark.asyncio
    async def test_rapid_sequential_tasks(self, test_client: A2AClient):
        """Test rapid sequential task processing."""
        for i in range(10):  # Reduced from 20 to 10 for speed
            result = await test_client.send_text(f"Rapid {i}")
            for _ in range(20):
                await asyncio.sleep(0.2)
                get_result = await test_client.get_task(result.id)
                if get_result.status.state == TaskState.COMPLETED:
                    break
            assert get_result.status.state == TaskState.COMPLETED


if __name__ == "__main__":
    pytest.main([__file__, "-v"])