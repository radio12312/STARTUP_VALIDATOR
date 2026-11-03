"""
Google A2A Protocol Models

Full implementation of the Google Agent-to-Agent (A2A) protocol specification.
All Pydantic models for AgentCard, AgentSkill, AgentCapabilities, Task, TaskStatus,
Message, Parts, Artifacts, and JSON-RPC 2.0 transport.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class TransportType(str, Enum):
    """Supported transport protocols for A2A communication."""
    HTTP = "http"
    GRPC = "grpc"
    WEBSOCKET = "websocket"


class AgentSkillCategory(str, Enum):
    """Categories of agent skills for discovery and routing."""
    RESEARCH = "research"
    VALIDATION = "validation"
    ANALYSIS = "analysis"
    PLANNING = "planning"
    EXECUTION = "execution"
    COMMUNICATION = "communication"
    DATA_PROCESSING = "data_processing"
    CODE_GENERATION = "code_generation"
    TESTING = "testing"
    DEPLOYMENT = "deployment"
    MONITORING = "monitoring"
    ORCHESTRATION = "orchestration"


class TaskState(str, Enum):
    """Task lifecycle states per A2A spec."""
    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class MessageRole(str, Enum):
    """Message roles in A2A conversation."""
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class PartType(str, Enum):
    """Types of message parts."""
    TEXT = "text"
    DATA = "data"
    FILE = "file"


class ArtifactType(str, Enum):
    """Types of artifacts produced by agents."""
    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"
    HTML = "html"
    IMAGE = "image"
    FILE = "file"
    CODE = "code"
    LOG = "log"
    REPORT = "report"


# --- JSON-RPC 2.0 Models ---

class JSONRPCRequest(BaseModel):
    """JSON-RPC 2.0 Request object."""
    jsonrpc: Literal["2.0"] = "2.0"
    method: str
    params: Optional[Dict[str, Any]] = None
    id: Optional[Union[str, int]] = None

    model_config = {"extra": "forbid"}


class JSONRPCResponse(BaseModel):
    """JSON-RPC 2.0 Response object."""
    jsonrpc: Literal["2.0"] = "2.0"
    result: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None
    id: Optional[Union[str, int]] = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def check_result_or_error(self) -> "JSONRPCResponse":
        if self.result is None and self.error is None:
            raise ValueError("Either result or error must be present")
        if self.result is not None and self.error is not None:
            raise ValueError("Cannot have both result and error")
        return self


class JSONRPCError(BaseModel):
    """JSON-RPC 2.0 Error object."""
    code: int
    message: str
    data: Optional[Any] = None

    model_config = {"extra": "forbid"}


class JSONRPCException(Exception):
    """Exception for JSON-RPC errors that can be raised and caught."""
    def __init__(self, code: int, message: str, data: Optional[Any] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def to_error_dict(self) -> Dict[str, Any]:
        """Convert to JSON-RPC error dict."""
        result = {"code": self.code, "message": self.message}
        if self.data is not None:
            result["data"] = self.data
        return result


class JSONRPCNotification(BaseModel):
    """JSON-RPC 2.0 Notification object (no id)."""
    jsonrpc: Literal["2.0"] = "2.0"
    method: str
    params: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


# --- A2A Core Models ---

class AgentCapabilities(BaseModel):
    """Capabilities that an agent exposes."""
    streaming: bool = Field(default=False, description="Supports Server-Sent Events streaming")
    pushNotifications: bool = Field(default=False, description="Supports push notifications")
    stateTransitionHistory: bool = Field(default=False, description="Supports task state history")
    multiTurn: bool = Field(default=True, description="Supports multi-turn conversations")
    parallelTasks: bool = Field(default=False, description="Supports parallel task execution")

    model_config = {"extra": "forbid"}


class AgentSkill(BaseModel):
    """A skill that an agent can perform."""
    id: str = Field(..., description="Unique skill identifier")
    name: str = Field(..., description="Human-readable skill name")
    description: str = Field(..., description="Detailed skill description")
    tags: List[str] = Field(default_factory=list, description="Skill tags for discovery")
    categories: List[AgentSkillCategory] = Field(
        default_factory=list,
        description="Skill categories"
    )
    examples: List[str] = Field(default_factory=list, description="Usage examples")
    inputModes: List[str] = Field(
        default_factory=lambda: ["text"],
        description="Supported input modes"
    )
    outputModes: List[str] = Field(
        default_factory=lambda: ["text"],
        description="Supported output modes"
    )
    parameters: Optional[Dict[str, Any]] = Field(
        default=None,
        description="JSON schema for skill parameters"
    )

    model_config = {"extra": "forbid"}


class AgentCard(BaseModel):
    """Agent Card - the identity and capability document for an A2A agent."""
    name: str = Field(..., description="Human-readable agent name")
    description: str = Field(..., description="Detailed agent description")
    url: str = Field(..., description="Agent's base URL for A2A communication")
    version: str = Field(default="1.0.0", description="Agent version")
    protocolVersion: str = Field(default="1.0", description="A2A protocol version")
    capabilities: AgentCapabilities = Field(
        default_factory=AgentCapabilities,
        description="Agent capabilities"
    )
    skills: List[AgentSkill] = Field(default_factory=list, description="Agent skills")
    defaultInputModes: List[str] = Field(
        default_factory=lambda: ["text"],
        description="Default input modes"
    )
    defaultOutputModes: List[str] = Field(
        default_factory=lambda: ["text"],
        description="Default output modes"
    )
    authentication: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Authentication requirements"
    )
    metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional metadata"
    )

    model_config = {"extra": "forbid"}


# --- Task Models ---

class TaskId(BaseModel):
    """Task identifier."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    model_config = {"extra": "forbid"}


class TaskStatus(BaseModel):
    """Current status of a task."""
    state: TaskState = TaskState.SUBMITTED
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    progress: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    model_config = {"extra": "forbid"}


class MessagePart(BaseModel):
    """A part of a message (text, data, or file)."""
    type: PartType
    text: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    file: Optional[Dict[str, Any]] = None  # {mimeType, bytes, name, uri}

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def validate_part_content(self) -> "MessagePart":
        if self.type == PartType.TEXT and self.text is None:
            raise ValueError("Text part must have text content")
        if self.type == PartType.DATA and self.data is None:
            raise ValueError("Data part must have data content")
        if self.type == PartType.FILE and self.file is None:
            raise ValueError("File part must have file content")
        return self


class Message(BaseModel):
    """A message in the A2A conversation."""
    role: MessageRole
    parts: List[MessagePart] = Field(..., min_length=1)
    messageId: str = Field(default_factory=lambda: str(uuid.uuid4()))
    taskId: Optional[str] = None
    contextId: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class ArtifactPart(BaseModel):
    """A part of an artifact."""
    type: PartType
    text: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    file: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class Artifact(BaseModel):
    """An artifact produced by an agent during task execution."""
    artifactId: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    type: ArtifactType = ArtifactType.TEXT
    parts: List[ArtifactPart] = Field(..., min_length=1)
    metadata: Optional[Dict[str, Any]] = None
    createdAt: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"extra": "forbid"}


class Task(BaseModel):
    """A task in the A2A protocol."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    contextId: Optional[str] = None
    status: TaskStatus = Field(default_factory=TaskStatus)
    messages: List[Message] = Field(default_factory=list)
    artifacts: List[Artifact] = Field(default_factory=list)
    metadata: Optional[Dict[str, Any]] = None
    createdAt: datetime = Field(default_factory=datetime.utcnow)
    updatedAt: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"extra": "forbid"}

    def add_message(self, message: Message) -> None:
        """Add a message to the task and update timestamp."""
        self.messages.append(message)
        self.updatedAt = datetime.utcnow()

    def add_artifact(self, artifact: Artifact) -> None:
        """Add an artifact to the task and update timestamp."""
        self.artifacts.append(artifact)
        self.updatedAt = datetime.utcnow()

    def update_status(
        self,
        state: TaskState,
        message: Optional[str] = None,
        progress: Optional[float] = None
    ) -> None:
        """Update task status."""
        self.status = TaskStatus(state=state, message=message, progress=progress)
        self.updatedAt = datetime.utcnow()


# --- A2A Method Parameters ---

class TaskSendParams(BaseModel):
    """Parameters for tasks/send method."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    message: Message
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class TaskGetParams(BaseModel):
    """Parameters for tasks/get method."""
    id: str
    historyLength: Optional[int] = None

    model_config = {"extra": "forbid"}


class TaskCancelParams(BaseModel):
    """Parameters for tasks/cancel method."""
    id: str

    model_config = {"extra": "forbid"}


class TaskSubscribeParams(BaseModel):
    """Parameters for tasks/subscribe method (SSE streaming)."""
    id: str

    model_config = {"extra": "forbid"}


class TaskResubscribeParams(BaseModel):
    """Parameters for tasks/resubscribe method."""
    id: str
    taskId: str

    model_config = {"extra": "forbid"}


class TaskPushNotificationConfigParams(BaseModel):
    """Parameters for tasks/pushNotificationConfig methods."""
    id: str
    pushNotificationConfig: Dict[str, Any]

    model_config = {"extra": "forbid"}


# --- A2A Method Results ---

class TaskResult(BaseModel):
    """Result for task operations."""
    id: str
    status: TaskStatus
    messages: Optional[List[Message]] = None
    artifacts: Optional[List[Artifact]] = None
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class TaskListResult(BaseModel):
    """Result for tasks/list method."""
    tasks: List[TaskResult]

    model_config = {"extra": "forbid"}


# --- Streaming Event Models ---

class TaskStatusUpdateEvent(BaseModel):
    """Event for task status updates via SSE."""
    taskId: str
    contextId: Optional[str] = None
    status: TaskStatus
    final: bool = False
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class TaskArtifactUpdateEvent(BaseModel):
    """Event for artifact updates via SSE."""
    taskId: str
    contextId: Optional[str] = None
    artifact: Artifact
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class TaskMessageEvent(BaseModel):
    """Event for new messages via SSE."""
    taskId: str
    contextId: Optional[str] = None
    message: Message
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"extra": "forbid"}


# Union type for all SSE events
SSEEvent = Union[
    TaskStatusUpdateEvent,
    TaskArtifactUpdateEvent,
    TaskMessageEvent
]


# --- Helper Functions ---

def create_text_part(text: str) -> MessagePart:
    """Create a text message part."""
    return MessagePart(type=PartType.TEXT, text=text)


def create_data_part(data: Dict[str, Any]) -> MessagePart:
    """Create a data message part."""
    return MessagePart(type=PartType.DATA, data=data)


def create_file_part(
    mime_type: str,
    name: str,
    bytes_content: Optional[str] = None,
    uri: Optional[str] = None
) -> MessagePart:
    """Create a file message part."""
    file_data = {"mimeType": mime_type, "name": name}
    if bytes_content:
        file_data["bytes"] = bytes_content
    if uri:
        file_data["uri"] = uri
    return MessagePart(type=PartType.FILE, file=file_data)


def create_user_message(
    parts: List[MessagePart],
    task_id: Optional[str] = None,
    context_id: Optional[str] = None
) -> Message:
    """Create a user message."""
    return Message(role=MessageRole.USER, parts=parts, taskId=task_id, contextId=context_id)


def create_agent_message(
    parts: List[MessagePart],
    task_id: Optional[str] = None,
    context_id: Optional[str] = None
) -> Message:
    """Create an agent message."""
    return Message(role=MessageRole.AGENT, parts=parts, taskId=task_id, contextId=context_id)


def create_text_artifact(
    name: str,
    text: str,
    description: Optional[str] = None
) -> Artifact:
    """Create a text artifact."""
    return Artifact(
        name=name,
        description=description,
        type=ArtifactType.TEXT,
        parts=[ArtifactPart(type=PartType.TEXT, text=text)]
    )


def create_json_artifact(
    name: str,
    data: Dict[str, Any],
    description: Optional[str] = None
) -> Artifact:
    """Create a JSON artifact."""
    return Artifact(
        name=name,
        description=description,
        type=ArtifactType.JSON,
        parts=[ArtifactPart(type=PartType.DATA, data=data)]
    )


def create_markdown_artifact(
    name: str,
    text: str,
    description: Optional[str] = None
) -> Artifact:
    """Create a markdown artifact."""
    return Artifact(
        name=name,
        description=description,
        type=ArtifactType.MARKDOWN,
        parts=[ArtifactPart(type=PartType.TEXT, text=text)]
    )