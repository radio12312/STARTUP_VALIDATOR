"""Pydantic models for state management system."""

from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from uuid import uuid4


class SessionStatus(str, Enum):
    """Session lifecycle status."""
    CREATED = "created"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    ARCHIVED = "archived"


class AgentRole(str, Enum):
    """Agent roles in the system."""
    ORCHESTRATOR = "orchestrator"
    RESEARCHER = "researcher"
    ANALYST = "analyst"
    WRITER = "writer"
    REVIEWER = "reviewer"
    VALIDATOR = "validator"
    CUSTOM = "custom"


class TaskStatus(str, Enum):
    """Task execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ValidationStatus(str, Enum):
    """Validation checkpoint status."""
    PASSED = "passed"
    FAILED = "failed"
    WARNING = "warning"
    PENDING = "pending"


class CrossValidationStatus(str, Enum):
    """Cross-validation status."""
    CONSISTENT = "consistent"
    INCONSISTENT = "inconsistent"
    PARTIAL = "partial"
    NOT_RUN = "not_run"


class SessionManifest(BaseModel):
    """Session manifest tracking session lifecycle."""
    model_config = ConfigDict(extra="allow")
    
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    description: Optional[str] = None
    status: SessionStatus = SessionStatus.CREATED
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    agent_count: int = 0
    task_count: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0


class AgentRecord(BaseModel):
    """Record of an agent's execution in a session."""
    model_config = ConfigDict(extra="allow")
    
    agent_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    role: AgentRole
    name: str
    model: str
    provider: str
    system_prompt: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    status: str = "pending"
    tokens_used: int = 0
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    iterations: int = 0
    errors: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TaskRecord(BaseModel):
    """Record of a task execution."""
    model_config = ConfigDict(extra="allow")
    
    task_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    agent_id: Optional[str] = None
    name: str
    description: Optional[str] = None
    task_type: str = "general"
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    tokens_used: int = 0
    cost_usd: float = 0.0
    retry_count: int = 0
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TokenSummary(BaseModel):
    """Token usage summary."""
    model_config = ConfigDict(extra="allow")
    
    session_id: Optional[str] = None
    agent_id: Optional[str] = None
    model: str
    provider: str
    operation: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SearchResult(BaseModel):
    """Vector search result."""
    model_config = ConfigDict(extra="allow")
    
    id: str
    collection: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    score: float
    distance: float
    session_id: Optional[str] = None
    agent_id: Optional[str] = None


class ValidationCheckpoint(BaseModel):
    """Validation checkpoint record."""
    model_config = ConfigDict(extra="allow")
    
    checkpoint_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    agent_id: Optional[str] = None
    task_id: Optional[str] = None
    name: str
    description: Optional[str] = None
    status: ValidationStatus = ValidationStatus.PENDING
    validator: str
    criteria: Dict[str, Any] = Field(default_factory=dict)
    result: Dict[str, Any] = Field(default_factory=dict)
    score: Optional[float] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    validated_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CrossValidationRecord(BaseModel):
    """Cross-validation between agents."""
    model_config = ConfigDict(extra="allow")
    
    validation_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    primary_agent_id: str
    secondary_agent_id: str
    task_id: Optional[str] = None
    status: CrossValidationStatus = CrossValidationStatus.NOT_RUN
    agreement_score: Optional[float] = None
    discrepancies: List[Dict[str, Any]] = Field(default_factory=list)
    primary_result: Dict[str, Any] = Field(default_factory=dict)
    secondary_result: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    validated_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ReliabilityReport(BaseModel):
    """Reliability report for a session."""
    model_config = ConfigDict(extra="allow")
    
    session_id: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    total_validations: int = 0
    passed_validations: int = 0
    failed_validations: int = 0
    warning_validations: int = 0
    total_cross_validations: int = 0
    consistent_cross_validations: int = 0
    inconsistent_cross_validations: int = 0
    overall_reliability_score: float = 0.0
    agent_reliability: Dict[str, float] = Field(default_factory=dict)
    validation_details: List[Dict[str, Any]] = Field(default_factory=list)
    cross_validation_details: List[Dict[str, Any]] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)


class AuditLogEntry(BaseModel):
    """Audit log entry for immutable trail."""
    model_config = ConfigDict(extra="allow")
    
    log_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    agent_id: Optional[str] = None
    task_id: Optional[str] = None
    event_type: str
    action: str
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    user: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class VectorDocument(BaseModel):
    """Document for vector store."""
    model_config = ConfigDict(extra="allow")
    
    id: str = Field(default_factory=lambda: str(uuid4()))
    collection: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    embedding: Optional[List[float]] = None
    session_id: Optional[str] = None
    agent_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class CollectionStats(BaseModel):
    """Statistics for a vector collection."""
    model_config = ConfigDict(extra="allow")
    
    collection_name: str
    document_count: int = 0
    total_characters: int = 0
    last_updated: Optional[datetime] = None


class StateStats(BaseModel):
    """Overall state statistics."""
    model_config = ConfigDict(extra="allow")
    
    total_sessions: int = 0
    active_sessions: int = 0
    total_agents: int = 0
    total_tasks: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    total_validations: int = 0
    total_cross_validations: int = 0
    vector_collections: Dict[str, CollectionStats] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=datetime.utcnow)