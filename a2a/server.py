"""
A2A Server Implementation

FastAPI-based A2A server with JSON-RPC 2.0 endpoints for task management,
agent card discovery, and Server-Sent Events streaming.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Set

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError
from sse_starlette.sse import EventSourceResponse

from a2a.protocol import (
    AgentCard,
    AgentCapabilities,
    Artifact,
    JSONRPCException,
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
    TaskPushNotificationConfigParams,
    TaskResult,
    TaskSendParams,
    TaskState,
    TaskStatus,
    TaskStatusUpdateEvent,
    TaskSubscribeParams,
    ArtifactType,
    ArtifactPart,
)
from a2a.agent_card import get_agent_card

logger = logging.getLogger(__name__)


# --- In-Memory Task Store ---

class TaskStore:
    """In-memory task store with SSE subscription support."""

    def __init__(self):
        self._tasks: Dict[str, Task] = {}
        self._subscribers: Dict[str, Set[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()

    async def create_task(self, task: Task) -> Task:
        """Create a new task."""
        async with self._lock:
            self._tasks[task.id] = task
            self._subscribers[task.id] = set()
        return task

    async def get_task(self, task_id: str, history_length: Optional[int] = None) -> Optional[Task]:
        """Get a task by ID."""
        async with self._lock:
            task = self._tasks.get(task_id)
            if task and history_length is not None and history_length > 0:
                # Return copy with limited history
                task_copy = task.model_copy(deep=True)
                task_copy.messages = task_copy.messages[-history_length:]
                return task_copy
            return task

    async def update_task(self, task: Task) -> Task:
        """Update an existing task and notify subscribers."""
        async with self._lock:
            if task.id not in self._tasks:
                raise KeyError(f"Task {task.id} not found")
            self._tasks[task.id] = task

            # Notify subscribers
            if task.id in self._subscribers:
                for queue in self._subscribers[task.id]:
                    try:
                        queue.put_nowait(task)
                    except asyncio.QueueFull:
                        pass
        return task

    async def add_message(self, task_id: str, message: Message) -> Task:
        """Add a message to a task."""
        task = await self.get_task(task_id)
        if not task:
            raise KeyError(f"Task {task_id} not found")
        task.add_message(message)
        return await self.update_task(task)

    async def add_artifact(self, task_id: str, artifact: Artifact) -> Task:
        """Add an artifact to a task."""
        task = await self.get_task(task_id)
        if not task:
            raise KeyError(f"Task {task_id} not found")
        task.add_artifact(artifact)
        return await self.update_task(task)

    async def update_status(
        self,
        task_id: str,
        state: TaskState,
        message: Optional[str] = None,
        progress: Optional[float] = None
    ) -> Task:
        """Update task status."""
        task = await self.get_task(task_id)
        if not task:
            raise KeyError(f"Task {task_id} not found")
        task.update_status(state, message, progress)
        return await self.update_task(task)

    async def cancel_task(self, task_id: str) -> Task:
        """Cancel a task."""
        return await self.update_status(task_id, TaskState.CANCELLED, "Task cancelled by user")

    async def subscribe(self, task_id: str) -> AsyncGenerator[Task, None]:
        """Subscribe to task updates via SSE."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            if task_id not in self._subscribers:
                self._subscribers[task_id] = set()
            self._subscribers[task_id].add(queue)

            # Send current state immediately
            task = self._tasks.get(task_id)
            if task:
                yield task

        try:
            while True:
                task = await queue.get()
                yield task
        finally:
            async with self._lock:
                if task_id in self._subscribers:
                    self._subscribers[task_id].discard(queue)

    async def list_tasks(self) -> List[Task]:
        """List all tasks."""
        async with self._lock:
            return list(self._tasks.values())


# --- A2A Server ---

class A2AServer:
    """A2A Protocol Server with JSON-RPC 2.0 and SSE support."""

    def __init__(
        self,
        agent_card: AgentCard,
        task_handler: Optional[Callable[[Task, Message], AsyncGenerator[Task, None]]] = None,
    ):
        self.agent_card = agent_card
        self.task_store = TaskStore()
        self.task_handler = task_handler or self._default_task_handler
        self._background_tasks: Set[asyncio.Task] = set()

    async def _default_task_handler(self, task: Task, message: Message) -> AsyncGenerator[Task, None]:
        """Default task handler - echoes the message back."""
        # Update status to working
        task.update_status(TaskState.WORKING, "Processing message...", 0.1)
        yield task

        # Simulate processing
        await asyncio.sleep(0.5)

        # Create response message
        response_parts = []
        for part in message.parts:
            if part.type == PartType.TEXT:
                response_parts.append(MessagePart(
                    type=PartType.TEXT,
                    text=f"Echo: {part.text}"
                ))
            elif part.type == PartType.DATA:
                response_parts.append(MessagePart(
                    type=PartType.DATA,
                    data={"echo": part.data, "processed": True}
                ))

        response_message = Message(
            role=MessageRole.AGENT,
            parts=response_parts,
            taskId=task.id,
            contextId=task.contextId
        )
        task.add_message(response_message)

        # Create artifact
        artifact = Artifact(
            name="response",
            description="Agent response",
            type=ArtifactType.TEXT,
            parts=[ArtifactPart(type=PartType.TEXT, text="Task completed successfully")]
        )
        task.add_artifact(artifact)

        # Complete task
        task.update_status(TaskState.COMPLETED, "Task completed", 1.0)
        yield task

    # --- JSON-RPC Methods ---

    async def handle_get_agent_card(self) -> AgentCard:
        """Return the agent card."""
        return self.agent_card

    async def handle_tasks_send(self, params: TaskSendParams) -> TaskResult:
        """Handle tasks/send - submit a new task or continue existing."""
        task_id = params.id
        message = params.message

        # Check if task exists
        existing_task = await self.task_store.get_task(task_id)

        if existing_task:
            # Continue existing task - reset status for new processing
            task = existing_task
            task.add_message(message)
            task.update_status(TaskState.SUBMITTED, "New message received")
        else:
            # Create new task
            task = Task(
                id=task_id,
                contextId=message.contextId,
                messages=[message],
                metadata=params.metadata
            )
            await self.task_store.create_task(task)

        # Process task in background (don't wait for completion)
        async def process_task():
            async for updated_task in self.task_handler(task, message):
                await self.task_store.update_task(updated_task)

        bg_task = asyncio.create_task(process_task())
        self._background_tasks.add(bg_task)
        bg_task.add_done_callback(self._background_tasks.discard)

        # Return current task state (submitted/working)
        return TaskResult(
            id=task.id,
            status=task.status,
            messages=task.messages,
            artifacts=task.artifacts,
            metadata=task.metadata
        )

    async def handle_tasks_get(self, params: TaskGetParams) -> TaskResult:
        """Handle tasks/get - retrieve task status and history."""
        task = await self.task_store.get_task(params.id, params.historyLength)
        if not task:
            raise JSONRPCException(code=-32001, message=f"Task {params.id} not found")

        return TaskResult(
            id=task.id,
            status=task.status,
            messages=task.messages,
            artifacts=task.artifacts,
            metadata=task.metadata
        )

    async def handle_tasks_cancel(self, params: TaskCancelParams) -> TaskResult:
        """Handle tasks/cancel - cancel a running task."""
        task = await self.task_store.cancel_task(params.id)
        return TaskResult(
            id=task.id,
            status=task.status,
            messages=task.messages,
            artifacts=task.artifacts,
            metadata=task.metadata
        )

    async def handle_tasks_subscribe(self, params: TaskSubscribeParams) -> AsyncGenerator[Dict, None]:
        """Handle tasks/subscribe - SSE stream for task updates."""
        task_id = params.id

        # Verify task exists
        task = await self.task_store.get_task(task_id)
        if not task:
            raise JSONRPCException(code=-32001, message=f"Task {task_id} not found")

        async for updated_task in self.task_store.subscribe(task_id):
            # Yield status update event
            yield {
                "event": "status",
                "data": TaskStatusUpdateEvent(
                    taskId=updated_task.id,
                    contextId=updated_task.contextId,
                    status=updated_task.status,
                    final=updated_task.status.state in (
                        TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED
                    )
                ).model_dump(mode="json")
            }

            # Yield new messages
            for msg in updated_task.messages:
                if msg.messageId not in getattr(self, '_sent_messages', set()):
                    if not hasattr(self, '_sent_messages'):
                        self._sent_messages = set()
                    self._sent_messages.add(msg.messageId)
                    yield {
                        "event": "message",
                        "data": TaskMessageEvent(
                            taskId=updated_task.id,
                            contextId=updated_task.contextId,
                            message=msg
                        ).model_dump(mode="json")
                    }

            # Yield new artifacts
            for artifact in updated_task.artifacts:
                if artifact.artifactId not in getattr(self, '_sent_artifacts', set()):
                    if not hasattr(self, '_sent_artifacts'):
                        self._sent_artifacts = set()
                    self._sent_artifacts.add(artifact.artifactId)
                    yield {
                        "event": "artifact",
                        "data": TaskArtifactUpdateEvent(
                            taskId=updated_task.id,
                            contextId=updated_task.contextId,
                            artifact=artifact
                        ).model_dump(mode="json")
                    }

            # Stop if task is final
            if updated_task.status.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED):
                break

    # --- JSON-RPC Dispatch ---

    async def dispatch(self, request: JSONRPCRequest) -> JSONRPCResponse:
        """Dispatch JSON-RPC request to appropriate handler."""
        method = request.method
        params = request.params or {}
        request_id = request.id

        try:
            if method == "agent/getAgentCard":
                result = await self.handle_get_agent_card()
                return JSONRPCResponse(id=request_id, result=result.model_dump(mode="json"))

            elif method == "tasks/send":
                send_params = TaskSendParams(**params)
                result = await self.handle_tasks_send(send_params)
                return JSONRPCResponse(id=request_id, result=result.model_dump(mode="json"))

            elif method == "tasks/get":
                get_params = TaskGetParams(**params)
                result = await self.handle_tasks_get(get_params)
                return JSONRPCResponse(id=request_id, result=result.model_dump(mode="json"))

            elif method == "tasks/cancel":
                cancel_params = TaskCancelParams(**params)
                result = await self.handle_tasks_cancel(cancel_params)
                return JSONRPCResponse(id=request_id, result=result.model_dump(mode="json"))

            elif method == "tasks/subscribe":
                # This returns an SSE stream, not a JSON-RPC response
                # Handled separately in the HTTP endpoint
                raise JSONRPCException(
                    code=-32600,
                    message="Use GET /tasks/subscribe for streaming"
                )

            elif method == "tasks/pushNotificationConfig/set":
                # Not implemented yet
                return JSONRPCResponse(
                    id=request_id,
                    result={"success": False, "message": "Push notifications not implemented"}
                )

            elif method == "tasks/pushNotificationConfig/get":
                return JSONRPCResponse(
                    id=request_id,
                    result={"pushNotificationConfig": None}
                )

            else:
                raise JSONRPCException(code=-32601, message=f"Method not found: {method}")

        except ValidationError as e:
            logger.error(f"Validation error: {e}")
            return JSONRPCResponse(
                id=request_id,
                error=JSONRPCException(code=-32602, message="Invalid params", data=str(e)).to_error_dict()
            )
        except JSONRPCException as e:
            return JSONRPCResponse(id=request_id, error=e.to_error_dict())
        except Exception as e:
            logger.exception(f"Error handling {method}")
            return JSONRPCResponse(
                id=request_id,
                error=JSONRPCException(code=-32603, message="Internal error", data=str(e)).to_error_dict()
            )


# --- FastAPI App Factory ---

def create_a2a_app(
    agent_card: AgentCard,
    task_handler: Optional[Callable[[Task, Message], AsyncGenerator[Task, None]]] = None,
    cors_origins: Optional[List[str]] = None,
) -> FastAPI:
    """Create FastAPI app with A2A endpoints."""

    server = A2AServer(agent_card, task_handler)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info(f"Starting A2A server for {agent_card.name} on {agent_card.url}")
        yield
        logger.info(f"Shutting down A2A server for {agent_card.name}")

    app = FastAPI(
        title=f"A2A Server - {agent_card.name}",
        description=agent_card.description,
        version=agent_card.version,
        lifespan=lifespan,
    )

    # CORS
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # --- JSON-RPC Endpoint ---

    @app.post("/")
    async def jsonrpc_endpoint(request: Request):
        """JSON-RPC 2.0 endpoint."""
        try:
            body = await request.json()
        except json.JSONDecodeError:
            return JSONResponse(
                status_code=400,
                content=JSONRPCResponse(
                    id=None,
                    error=JSONRPCException(code=-32700, message="Parse error").to_error_dict()
                ).model_dump(mode="json", exclude_none=True)
            )

        # Handle batch requests
        if isinstance(body, list):
            responses = []
            for item in body:
                try:
                    rpc_request = JSONRPCRequest(**item)
                    response = await server.dispatch(rpc_request)
                    responses.append(response.model_dump(mode="json", exclude_none=True))
                except ValidationError:
                    responses.append(
                        JSONRPCResponse(
                            id=item.get("id"),
                            error=JSONRPCException(code=-32600, message="Invalid Request").to_error_dict()
                        ).model_dump(mode="json", exclude_none=True)
                    )
            return JSONResponse(content=responses)

        # Single request
        try:
            rpc_request = JSONRPCRequest(**body)
        except ValidationError:
            return JSONResponse(
                status_code=400,
                content=JSONRPCResponse(
                    id=body.get("id"),
                    error=JSONRPCException(code=-32600, message="Invalid Request").to_error_dict()
                ).model_dump(mode="json", exclude_none=True)
            )

        response = await server.dispatch(rpc_request)
        return JSONResponse(content=response.model_dump(mode="json", exclude_none=True))

    # --- Agent Card Endpoint ---

    @app.get("/.well-known/agent-card.json")
    async def agent_card_endpoint():
        """Agent card discovery endpoint."""
        return JSONResponse(content=agent_card.model_dump(mode="json"))

    # --- SSE Streaming Endpoint ---

    @app.get("/tasks/subscribe")
    async def sse_subscribe(task_id: str):
        """SSE endpoint for task streaming."""
        async def event_generator():
            try:
                async for event_data in server.handle_tasks_subscribe(TaskSubscribeParams(id=task_id)):
                    yield {
                        "event": event_data["event"],
                        "data": json.dumps(event_data["data"])
                    }
            except JSONRPCException as e:
                yield {"event": "error", "data": json.dumps(e.to_error_dict())}
            except Exception as e:
                logger.exception("SSE error")
                yield {"event": "error", "data": json.dumps({"message": str(e)})}

        return EventSourceResponse(event_generator())

    # --- Health Check ---

    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "healthy", "agent": agent_card.name, "version": agent_card.version}

    # --- Task List (Debug) ---

    @app.get("/debug/tasks")
    async def list_tasks():
        """List all tasks (debug endpoint)."""
        tasks = await server.task_store.list_tasks()
        return {"tasks": [t.model_dump(mode="json") for t in tasks]}

    return app


# --- Utility to run server ---

async def run_server(
    agent_card: AgentCard,
    host: str = "localhost",
    port: int = 8000,
    task_handler: Optional[Callable] = None,
    cors_origins: Optional[List[str]] = None,
) -> None:
    """Run the A2A server with uvicorn."""
    import uvicorn

    app = create_a2a_app(agent_card, task_handler, cors_origins)
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()