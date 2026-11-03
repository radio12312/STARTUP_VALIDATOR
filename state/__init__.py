"""State Management Module

Hybrid State Manager combining:
- File-based storage (markdown/JSON/JSONL) for human-readable context and audit trails
- SQLite storage for ACID transactions, structured queries, and token accounting
- ChromaDB vector store for semantic search and cross-session knowledge retrieval
"""

from .schemas import (
    # Enums
    SessionStatus,
    AgentRole,
    TaskStatus,
    ValidationStatus,
    CrossValidationStatus,
    
    # Models
    SessionManifest,
    AgentRecord,
    TaskRecord,
    TokenSummary,
    SearchResult,
    ValidationCheckpoint,
    CrossValidationRecord,
    ReliabilityReport,
    AuditLogEntry,
    VectorDocument,
    CollectionStats,
    StateStats,
)

from .file_store import FileStore
from .sqlite_store import SqliteStore
from .vector_store import VectorStore
from .manager import StateManager

__all__ = [
    # Enums
    "SessionStatus",
    "AgentRole",
    "TaskStatus",
    "ValidationStatus",
    "CrossValidationStatus",
    
    # Models
    "SessionManifest",
    "AgentRecord",
    "TaskRecord",
    "TokenSummary",
    "SearchResult",
    "ValidationCheckpoint",
    "CrossValidationRecord",
    "ReliabilityReport",
    "AuditLogEntry",
    "VectorDocument",
    "CollectionStats",
    "StateStats",
    
    # Stores
    "FileStore",
    "SqliteStore",
    "VectorStore",
    
    # Manager
    "StateManager",
]

__version__ = "1.0.0"