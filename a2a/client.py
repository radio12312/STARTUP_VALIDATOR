"""
A2A Client Implementation

Async HTTP client for A2A protocol with JSON-RPC 2.0 and SSE streaming support.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, List, Optional, Union

import httpx
from pydantic import ValidationError

from a2a.protocol import (
    AgentCard,
    Artifact,
    JSONRPCError,
    JSONRPCRequest,
    JSONRPCResponse,
    Message,
    MessagePart,
    MessageRole,
    PartType,
    Task,
    TaskArtifactUpdateEvent,
    TaskCancelParams,
    TaskGetParams,
    TaskId,
    TaskMessageEvent,
    TaskResult,
    TaskSendParams,
    TaskState,
    TaskStatus,
    TaskStatusUpdateEvent,
    TaskSubscribeParams,
    ArtifactType,
    ArtifactPart,
    create_text_part,
    create_data_part,
    create_user_message,
)

logger = logging.getLogger(__name__)


class A2AClientError(Exception):
    """Base exception for A2A client errors."""
    pass


class A2AConnectionError(A2AClientError):
    """Connection-related errors."""
    pass


class A2ATaskError(A2AClientError):
    """Task-related errors."""
    def __init__(self, message: str, task_id: Optional[str] = None, code: Optional[int] = None):
        super().__init__(message)
        self.task_id = task_id
        self.code = code


class A2AClient:
    """Async A2A Protocol Client with JSON-RPC and SSE support."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 300.0,
        headers: Optional[Dict[str, str]] = None,
    ):
        """
        Initialize A2A client.

        Args:
            base_url: Base URL of the A2A agent (e.g., "http://localhost:8000")
            timeout: Request timeout in seconds
            headers: Additional headers to include in requests
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.default_headers = headers or {}
        self._client: Optional[httpx.AsyncClient] = None
        self._agent_card: Optional[AgentCard] = None

    async def __aenter__(self) -> "A2AClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.disconnect()

    async def connect(self) -> None:
        """Establish HTTP connection."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout),
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                    **self.default_headers,
                },
            )
            # Fetch agent card on connect
            await self.get_agent_card()

    async def disconnect(self) -> None:
        """Close HTTP connection."""
        if self._client:
            await self._client.aclose()
            self._client = None

    @property
    def agent_card(self) -> Optional[AgentCard]:
        """Get cached agent card."""
        return self._agent_card

    async def get_agent_card(self, force_refresh: bool = False) -> AgentCard:
        """Get agent card from the server."""
        if self._agent_card and not force_refresh:
            return self._agent_card

        if not self._client:
            await self.connect()

        try:
            response = await self._client.get("/.well-known/agent-card.json")
            response.raise_for_status()
            self._agent_card = AgentCard(**response.json())
            return self._agent_card
        except httpx.HTTPError as e:
            raise A2AConnectionError(f"Failed to fetch agent card: {e}")

    # --- JSON-RPC Helpers ---

    async def _send_request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        request_id: Optional[Union[str, int]] = None,
    ) -> JSONRPCResponse:
        """Send JSON-RPC request."""
        if not self._client:
            await self.connect()

        request = JSONRPCRequest(
            method=method,
            params=params,
            id=request_id or str(uuid.uuid4())
        )

        try:
            response = await self._client.post(
                "/",
                json=request.model_dump(mode="json", exclude_none=True)
            )
            response.raise_for_status()
            data = response.json()

            # Handle batch response
            if isinstance(data, list):
                # Return first response for batch (should not happen for single requests)
                data = data[0] if data else {}

            return JSONRPCResponse(**data)
        except httpx.HTTPError as e:
            raise A2AConnectionError(f"Request failed: {e}")
        except ValidationError as e:
            raise A2AClientError(f"Invalid response: {e}")

    def _check_response(self, response: JSONRPCResponse) -> Any:
        """Check JSON-RPC response for errors."""
        if response.error:
            # Handle both dict and object error formats
            if isinstance(response.error, dict):
                message = response.error.get("message", "Unknown error")
                code = response.error.get("code")
            else:
                message = getattr(response.error, "message", "Unknown error")
                code = getattr(response.error, "code", None)
            raise A2ATaskError(message, code=code)
        return response.result

    # --- Task Operations ---

    async def send_task(
        self,
        message: Message,
        task_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TaskResult:
        """
        Send a task to the agent (tasks/send).

        Args:
            message: The message to send
            task_id: Optional task ID (generated if not provided)
            metadata: Optional metadata for the task

        Returns:
            TaskResult with current task state
        """
        send_params = TaskSendParams(
            id=task_id or str(uuid.uuid4()),
            message=message,
            metadata=metadata
        )

        response = await self._send_request("tasks/send", send_params.model_dump(mode="json"))
        result_data = self._check_response(response)
        return TaskResult(**result_data)

    async def get_task(
        self,
        task_id: str,
        history_length: Optional[int] = None,
    ) -> TaskResult:
        """
        Get task status and history (tasks/get).

        Args:
            task_id: Task ID to retrieve
            history_length: Optional limit on message history

        Returns:
            TaskResult with task state and history
        """
        get_params = TaskGetParams(id=task_id, historyLength=history_length)
        response = await self._send_request("tasks/get", get_params.model_dump(mode="json"))
        result_data = self._check_response(response)
        return TaskResult(**result_data)

    async def cancel_task(self, task_id: str) -> TaskResult:
        """
        Cancel a running task (tasks/cancel).

        Args:
            task_id: Task ID to cancel

        Returns:
            TaskResult with final task state
        """
        cancel_params = TaskCancelParams(id=task_id)
        response = await self._send_request("tasks/cancel", cancel_params.model_dump(mode="json"))
        result_data = self._check_response(response)
        return TaskResult(**result_data)

    # --- SSE Streaming ---

    async def subscribe_task(
        self,
        task_id: str,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Subscribe to task updates via SSE (tasks/subscribe).

        Yields:
            Event dictionaries with 'event' and 'data' keys
        """
        if not self._client:
            await self.connect()

        url = f"{self.base_url}/tasks/subscribe"
        params = {"task_id": task_id}

        try:
            async with self._client.stream("GET", url, params=params) as response:
                response.raise_for_status()

                async for line in response.aiter_lines():
                    if not line.strip():
                        continue

                    # Parse SSE format
                    if line.startswith("event:"):
                        event_type = line[6:].strip()
                    elif line.startswith("data:"):
                        data_str = line[5:].strip()
                        try:
                            data = json.loads(data_str)
                            yield {"event": event_type, "data": data}
                        except json.JSONDecodeError:
                            yield {"event": event_type, "data": data_str}
                    elif line.startswith(":"):
                        # Comment/heartbeat, ignore
                        continue

        except httpx.HTTPError as e:
            raise A2AConnectionError(f"SSE connection failed: {e}")

    async def stream_task(
        self,
        message: Message,
        task_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        poll_interval: float = 1.0,
    ) -> AsyncGenerator[Task, None]:
        """
        Send task and stream updates until completion.

        This is a high-level method that combines send_task with SSE subscription.

        Args:
            message: The message to send
            task_id: Optional task ID
            metadata: Optional metadata
            poll_interval: Polling interval for non-SSE fallback

        Yields:
            Task objects as they update
        """
        # Send initial task
        result = await self.send_task(message, task_id, metadata)
        task = Task(
            id=result.id,
            status=result.status,
            messages=result.messages or [],
            artifacts=result.artifacts or [],
            metadata=result.metadata,
        )
        yield task

        # If already complete, return
        if task.status.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED):
            return

        # Subscribe to updates via SSE
        try:
            async for event in self.subscribe_task(task.id):
                event_type = event.get("event")
                data = event.get("data", {})

                if event_type == "status":
                    status_event = TaskStatusUpdateEvent(**data)
                    task.status = status_event.status
                    yield task
                    if status_event.final:
                        break

                elif event_type == "message":
                    msg_event = TaskMessageEvent(**data)
                    task.messages.append(msg_event.message)
                    yield task

                elif event_type == "artifact":
                    artifact_event = TaskArtifactUpdateEvent(**data)
                    task.artifacts.append(artifact_event.artifact)
                    yield task

                elif event_type == "error":
                    logger.error(f"SSE error: {data}")
                    raise A2ATaskError(f"Stream error: {data}")

        except A2AConnectionError:
            # Fallback to polling
            logger.warning("SSE failed, falling back to polling")
            async for updated_task in self._poll_task(task.id, poll_interval):
                task = updated_task
                yield task
                if task.status.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED):
                    break

    async def _poll_task(
        self,
        task_id: str,
        interval: float,
    ) -> AsyncGenerator[Task, None]:
        """Poll task for updates (fallback when SSE unavailable)."""
        last_update = datetime.utcnow()

        while True:
            await asyncio.sleep(interval)
            result = await self.get_task(task_id)
            task = Task(
                id=result.id,
                status=result.status,
                messages=result.messages or [],
                artifacts=result.artifacts or [],
                metadata=result.metadata,
            )
            yield task

            if task.status.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED):
                break

            # Avoid busy-waiting if no updates
            if task.updatedAt == last_update:
                await asyncio.sleep(interval)
            last_update = task.updatedAt

    # --- Convenience Methods ---

    async def send_text(
        self,
        text: str,
        task_id: Optional[str] = None,
        context_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TaskResult:
        """Send a simple text message."""
        message = create_user_message(
            parts=[create_text_part(text)],
            task_id=task_id,
            context_id=context_id
        )
        return await self.send_task(message, task_id, metadata)

    async def send_data(
        self,
        data: Dict[str, Any],
        task_id: Optional[str] = None,
        context_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TaskResult:
        """Send a data message."""
        message = create_user_message(
            parts=[create_data_part(data)],
            task_id=task_id,
            context_id=context_id
        )
        return await self.send_task(message, task_id, metadata)

    async def stream_text(
        self,
        text: str,
        task_id: Optional[str] = None,
        context_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[Task, None]:
        """Send text and stream response."""
        message = create_user_message(
            parts=[create_text_part(text)],
            task_id=task_id,
            context_id=context_id
        )
        async for task in self.stream_task(message, task_id, metadata):
            yield task

    async def validate_startup_idea(
        self,
        idea: str,
        depth: str = "standard",
        focus_areas: Optional[List[str]] = None,
    ) -> AsyncGenerator[Task, None]:
        """
        High-level method to validate a startup idea via the supervisor agent.

        Args:
            idea: Startup idea description
            depth: Validation depth ("quick", "standard", "deep")
            focus_areas: Optional list of focus areas

        Yields:
            Task updates as validation progresses
        """
        data = {
            "idea": idea,
            "depth": depth,
            "focus_areas": focus_areas or []
        }
        message = create_user_message(parts=[create_data_part(data)])

        async for task in self.stream_task(message):
            yield task

    def get_task_result_text(self, task: Task) -> str:
        """Extract text content from task artifacts and messages."""
        texts = []

        # Get from artifacts
        for artifact in task.artifacts:
            for part in artifact.parts:
                if part.type == PartType.TEXT and part.text:
                    texts.append(part.text)
                elif part.type == PartType.DATA and part.data:
                    texts.append(json.dumps(part.data, indent=2))

        # Get from agent messages
        for message in task.messages:
            if message.role == MessageRole.AGENT:
                for part in message.parts:
                    if part.type == PartType.TEXT and part.text:
                        texts.append(part.text)

        return "\n\n".join(texts) if texts else "No result content"

    def get_task_artifacts(self, task: Task) -> List[Artifact]:
        """Get all artifacts from a task."""
        return task.artifacts


# --- Multi-Agent Client ---

class MultiAgentClient:
    """Client for managing multiple A2A agents."""

    def __init__(
        self,
        base_url: str = "http://localhost",
        ports: Optional[Dict[str, int]] = None,
        timeout: float = 300.0,
    ):
        """
        Initialize multi-agent client.

        Args:
            base_url: Base URL for all agents
            ports: Dict mapping agent_type to port
            timeout: Request timeout
        """
        self.base_url = base_url
        self.ports = ports or {
            "supervisor": 8000,
            "market_research": 8001,
            "pain_point_validator": 8002,
            "solution_fit_analyzer": 8003,
            "business_model_validator": 8004,
            "gtm_strategist": 8005,
            "report_generator": 8006,
        }
        self.timeout = timeout
        self._clients: Dict[str, A2AClient] = {}

    async def get_client(self, agent_type: str) -> A2AClient:
        """Get or create client for agent type."""
        if agent_type not in self._clients:
            port = self.ports.get(agent_type)
            if port is None:
                raise ValueError(f"Unknown agent type: {agent_type}")
            url = f"{self.base_url}:{port}"
            self._clients[agent_type] = A2AClient(url, timeout=self.timeout)
            await self._clients[agent_type].connect()
        return self._clients[agent_type]

    async def get_agent_card(self, agent_type: str) -> AgentCard:
        """Get agent card for agent type."""
        client = await self.get_client(agent_type)
        return await client.get_agent_card()

    async def close_all(self) -> None:
        """Close all clients."""
        for client in self._clients.values():
            await client.disconnect()
        self._clients.clear()

    async def __aenter__(self) -> "MultiAgentClient":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close_all()