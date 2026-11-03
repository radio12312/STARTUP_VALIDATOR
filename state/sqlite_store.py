"""SQLite storage for structured queries and ACID transactions."""

import sqlite3
import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from contextlib import contextmanager
from uuid import uuid4

from .schemas import (
    SessionManifest, AgentRecord, TaskRecord, TokenSummary,
    ValidationCheckpoint, CrossValidationRecord, AuditLogEntry,
    SessionStatus, TaskStatus, ValidationStatus, CrossValidationStatus
)


class SqliteStore:
    """SQLite storage with schema for sessions, agents, tokens, tasks, validations."""
    
    def __init__(self, db_path: str = "./workspace/state.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
    
    def _init_schema(self) -> None:
        """Initialize database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    status TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    updated_at TIMESTAMP NOT NULL,
                    completed_at TIMESTAMP,
                    tags TEXT,  -- JSON array
                    metadata TEXT,  -- JSON object
                    agent_count INTEGER DEFAULT 0,
                    task_count INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    total_cost_usd REAL DEFAULT 0.0
                )
            """)
            
            # Agents table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    agent_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    name TEXT NOT NULL,
                    model TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    system_prompt TEXT,
                    created_at TIMESTAMP NOT NULL,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP,
                    status TEXT NOT NULL,
                    tokens_used INTEGER DEFAULT 0,
                    cost_usd REAL DEFAULT 0.0,
                    input_tokens INTEGER DEFAULT 0,
                    output_tokens INTEGER DEFAULT 0,
                    iterations INTEGER DEFAULT 0,
                    errors TEXT,  -- JSON array
                    metadata TEXT,  -- JSON object
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE
                )
            """)
            
            # Tasks table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    agent_id TEXT,
                    name TEXT NOT NULL,
                    description TEXT,
                    task_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP,
                    input_data TEXT,  -- JSON object
                    output_data TEXT,  -- JSON object
                    tokens_used INTEGER DEFAULT 0,
                    cost_usd REAL DEFAULT 0.0,
                    retry_count INTEGER DEFAULT 0,
                    error TEXT,
                    metadata TEXT,  -- JSON object
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE,
                    FOREIGN KEY (agent_id) REFERENCES agents (agent_id) ON DELETE SET NULL
                )
            """)
            
            # Token usage table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS token_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    agent_id TEXT,
                    model TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    cost_usd REAL DEFAULT 0.0,
                    timestamp TIMESTAMP NOT NULL,
                    metadata TEXT,  -- JSON object
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE,
                    FOREIGN KEY (agent_id) REFERENCES agents (agent_id) ON DELETE SET NULL
                )
            """)
            
            # Validation checkpoints table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS validation_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    agent_id TEXT,
                    task_id TEXT,
                    name TEXT NOT NULL,
                    description TEXT,
                    status TEXT NOT NULL,
                    validator TEXT NOT NULL,
                    criteria TEXT,  -- JSON object
                    result TEXT,  -- JSON object
                    score REAL,
                    created_at TIMESTAMP NOT NULL,
                    validated_at TIMESTAMP,
                    metadata TEXT,  -- JSON object
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE,
                    FOREIGN KEY (agent_id) REFERENCES agents (agent_id) ON DELETE SET NULL,
                    FOREIGN KEY (task_id) REFERENCES tasks (task_id) ON DELETE SET NULL
                )
            """)
            
            # Cross validations table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cross_validations (
                    validation_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    primary_agent_id TEXT NOT NULL,
                    secondary_agent_id TEXT NOT NULL,
                    task_id TEXT,
                    status TEXT NOT NULL,
                    agreement_score REAL,
                    discrepancies TEXT,  -- JSON array
                    primary_result TEXT,  -- JSON object
                    secondary_result TEXT,  -- JSON object
                    created_at TIMESTAMP NOT NULL,
                    validated_at TIMESTAMP,
                    metadata TEXT,  -- JSON object
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE,
                    FOREIGN KEY (primary_agent_id) REFERENCES agents (agent_id) ON DELETE CASCADE,
                    FOREIGN KEY (secondary_agent_id) REFERENCES agents (agent_id) ON DELETE CASCADE,
                    FOREIGN KEY (task_id) REFERENCES tasks (task_id) ON DELETE SET NULL
                )
            """)
            
            # Audit logs table (queryable)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    log_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    agent_id TEXT,
                    task_id TEXT,
                    event_type TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT,  -- JSON object
                    timestamp TIMESTAMP NOT NULL,
                    user TEXT,
                    metadata TEXT,  -- JSON object
                    FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE,
                    FOREIGN KEY (agent_id) REFERENCES agents (agent_id) ON DELETE SET NULL,
                    FOREIGN KEY (task_id) REFERENCES tasks (task_id) ON DELETE SET NULL
                )
            """)
            
            # Create indexes for common queries
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_agents_session ON agents (session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_session ON tasks (session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_agent ON tasks (agent_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_token_usage_session ON token_usage (session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_token_usage_agent ON token_usage (agent_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_token_usage_model ON token_usage (model)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_validations_session ON validation_checkpoints (session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_cross_validations_session ON cross_validations (session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_logs (session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs (timestamp)")
            
            conn.commit()
    
    @contextmanager
    def _get_connection(self):
        """Get database connection with row factory."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    @contextmanager
    def transaction(self):
        """Context manager for database transactions."""
        with self._get_connection() as conn:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
    
    # ==================== Session Manifest ====================
    
    def save_session(self, manifest: SessionManifest) -> None:
        """Save or update session manifest."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO sessions 
                (session_id, name, description, status, created_at, updated_at, completed_at, tags, metadata, agent_count, task_count, total_tokens, total_cost_usd)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                manifest.session_id,
                manifest.name,
                manifest.description,
                manifest.status.value,
                manifest.created_at.isoformat(),
                manifest.updated_at.isoformat(),
                manifest.completed_at.isoformat() if manifest.completed_at else None,
                json.dumps(manifest.tags),
                json.dumps(manifest.metadata),
                manifest.agent_count,
                manifest.task_count,
                manifest.total_tokens,
                manifest.total_cost_usd
            ))
    
    def load_session(self, session_id: str) -> Optional[SessionManifest]:
        """Load session manifest by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return SessionManifest(
                session_id=row["session_id"],
                name=row["name"],
                description=row["description"],
                status=SessionStatus(row["status"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
                completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
                tags=json.loads(row["tags"]) if row["tags"] else [],
                metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                agent_count=row["agent_count"],
                task_count=row["task_count"],
                total_tokens=row["total_tokens"],
                total_cost_usd=row["total_cost_usd"]
            )
    
    def list_sessions(self, status: Optional[SessionStatus] = None, limit: int = 100, offset: int = 0) -> List[SessionManifest]:
        """List sessions with optional status filter."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            if status:
                cursor.execute(
                    "SELECT * FROM sessions WHERE status = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (status.value, limit, offset)
                )
            else:
                cursor.execute(
                    "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (limit, offset)
                )
            
            sessions = []
            for row in cursor.fetchall():
                sessions.append(SessionManifest(
                    session_id=row["session_id"],
                    name=row["name"],
                    description=row["description"],
                    status=SessionStatus(row["status"]),
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                    completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
                    tags=json.loads(row["tags"]) if row["tags"] else [],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                    agent_count=row["agent_count"],
                    task_count=row["task_count"],
                    total_tokens=row["total_tokens"],
                    total_cost_usd=row["total_cost_usd"]
                ))
            return sessions
    
    def update_session_status(self, session_id: str, status: SessionStatus) -> None:
        """Update session status."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE sessions SET status = ?, updated_at = ? WHERE session_id = ?",
                (status.value, datetime.utcnow().isoformat(), session_id)
            )
    
    def update_session_stats(self, session_id: str, agent_count: int = None, task_count: int = None, 
                            total_tokens: int = None, total_cost_usd: float = None) -> None:
        """Update session statistics."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            
            updates = ["updated_at = ?"]
            params = [datetime.utcnow().isoformat()]
            
            if agent_count is not None:
                updates.append("agent_count = ?")
                params.append(agent_count)
            if task_count is not None:
                updates.append("task_count = ?")
                params.append(task_count)
            if total_tokens is not None:
                updates.append("total_tokens = ?")
                params.append(total_tokens)
            if total_cost_usd is not None:
                updates.append("total_cost_usd = ?")
                params.append(total_cost_usd)
            
            params.append(session_id)
            cursor.execute(f"UPDATE sessions SET {', '.join(updates)} WHERE session_id = ?", params)
    
    # ==================== Agent Records ====================
    
    def save_agent(self, record: AgentRecord) -> None:
        """Save or update agent record."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO agents
                (agent_id, session_id, role, name, model, provider, system_prompt, created_at,
                 started_at, completed_at, status, tokens_used, cost_usd, input_tokens, output_tokens,
                 iterations, errors, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record.agent_id,
                record.session_id,
                record.role.value,
                record.name,
                record.model,
                record.provider,
                record.system_prompt,
                record.created_at.isoformat(),
                record.started_at.isoformat() if record.started_at else None,
                record.completed_at.isoformat() if record.completed_at else None,
                record.status,
                record.tokens_used,
                record.cost_usd,
                record.input_tokens,
                record.output_tokens,
                record.iterations,
                json.dumps(record.errors),
                json.dumps(record.metadata)
            ))
    
    def load_agent(self, agent_id: str) -> Optional[AgentRecord]:
        """Load agent record by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return AgentRecord(
                agent_id=row["agent_id"],
                session_id=row["session_id"],
                role=row["role"],
                name=row["name"],
                model=row["model"],
                provider=row["provider"],
                system_prompt=row["system_prompt"],
                created_at=datetime.fromisoformat(row["created_at"]),
                started_at=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
                completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
                status=row["status"],
                tokens_used=row["tokens_used"],
                cost_usd=row["cost_usd"],
                input_tokens=row["input_tokens"],
                output_tokens=row["output_tokens"],
                iterations=row["iterations"],
                errors=json.loads(row["errors"]) if row["errors"] else [],
                metadata=json.loads(row["metadata"]) if row["metadata"] else {}
            )
    
    def list_agents(self, session_id: str) -> List[AgentRecord]:
        """List all agents for a session."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM agents WHERE session_id = ? ORDER BY created_at", (session_id,))
            
            agents = []
            for row in cursor.fetchall():
                agents.append(AgentRecord(
                    agent_id=row["agent_id"],
                    session_id=row["session_id"],
                    role=row["role"],
                    name=row["name"],
                    model=row["model"],
                    provider=row["provider"],
                    system_prompt=row["system_prompt"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    started_at=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
                    completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
                    status=row["status"],
                    tokens_used=row["tokens_used"],
                    cost_usd=row["cost_usd"],
                    input_tokens=row["input_tokens"],
                    output_tokens=row["output_tokens"],
                    iterations=row["iterations"],
                    errors=json.loads(row["errors"]) if row["errors"] else [],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {}
                ))
            return agents
    
    # ==================== Task Records ====================
    
    def save_task(self, record: TaskRecord) -> None:
        """Save or update task record."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO tasks
                (task_id, session_id, agent_id, name, description, task_type, status, created_at,
                 started_at, completed_at, input_data, output_data, tokens_used, cost_usd,
                 retry_count, error, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record.task_id,
                record.session_id,
                record.agent_id,
                record.name,
                record.description,
                record.task_type,
                record.status.value,
                record.created_at.isoformat(),
                record.started_at.isoformat() if record.started_at else None,
                record.completed_at.isoformat() if record.completed_at else None,
                json.dumps(record.input_data),
                json.dumps(record.output_data),
                record.tokens_used,
                record.cost_usd,
                record.retry_count,
                record.error,
                json.dumps(record.metadata)
            ))
    
    def load_task(self, task_id: str) -> Optional[TaskRecord]:
        """Load task record by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return TaskRecord(
                task_id=row["task_id"],
                session_id=row["session_id"],
                agent_id=row["agent_id"],
                name=row["name"],
                description=row["description"],
                task_type=row["task_type"],
                status=TaskStatus(row["status"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                started_at=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
                completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
                input_data=json.loads(row["input_data"]) if row["input_data"] else {},
                output_data=json.loads(row["output_data"]) if row["output_data"] else {},
                tokens_used=row["tokens_used"],
                cost_usd=row["cost_usd"],
                retry_count=row["retry_count"],
                error=row["error"],
                metadata=json.loads(row["metadata"]) if row["metadata"] else {}
            )
    
    def list_tasks(self, session_id: str, agent_id: Optional[str] = None, 
                   status: Optional[TaskStatus] = None) -> List[TaskRecord]:
        """List tasks for a session with optional filters."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            query = "SELECT * FROM tasks WHERE session_id = ?"
            params = [session_id]
            
            if agent_id:
                query += " AND agent_id = ?"
                params.append(agent_id)
            if status:
                query += " AND status = ?"
                params.append(status.value)
            
            query += " ORDER BY created_at"
            cursor.execute(query, params)
            
            tasks = []
            for row in cursor.fetchall():
                tasks.append(TaskRecord(
                    task_id=row["task_id"],
                    session_id=row["session_id"],
                    agent_id=row["agent_id"],
                    name=row["name"],
                    description=row["description"],
                    task_type=row["task_type"],
                    status=TaskStatus(row["status"]),
                    created_at=datetime.fromisoformat(row["created_at"]),
                    started_at=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
                    completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
                    input_data=json.loads(row["input_data"]) if row["input_data"] else {},
                    output_data=json.loads(row["output_data"]) if row["output_data"] else {},
                    tokens_used=row["tokens_used"],
                    cost_usd=row["cost_usd"],
                    retry_count=row["retry_count"],
                    error=row["error"],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {}
                ))
            return tasks
    
    # ==================== Token Usage ====================
    
    def save_token_usage(self, usage: TokenSummary) -> None:
        """Save token usage record."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO token_usage
                (session_id, agent_id, model, provider, operation, prompt_tokens, completion_tokens,
                 total_tokens, cost_usd, timestamp, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                usage.session_id,
                usage.agent_id,
                usage.model,
                usage.provider,
                usage.operation,
                usage.prompt_tokens,
                usage.completion_tokens,
                usage.total_tokens,
                usage.cost_usd,
                usage.timestamp.isoformat(),
                json.dumps(usage.metadata)
            ))
    
    def get_token_usage(self, session_id: Optional[str] = None, agent_id: Optional[str] = None,
                       model: Optional[str] = None, provider: Optional[str] = None,
                       operation: Optional[str] = None, start_date: Optional[datetime] = None,
                       end_date: Optional[datetime] = None) -> List[TokenSummary]:
        """Query token usage with filters."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            query = "SELECT * FROM token_usage WHERE 1=1"
            params = []
            
            if session_id:
                query += " AND session_id = ?"
                params.append(session_id)
            if agent_id:
                query += " AND agent_id = ?"
                params.append(agent_id)
            if model:
                query += " AND model = ?"
                params.append(model)
            if provider:
                query += " AND provider = ?"
                params.append(provider)
            if operation:
                query += " AND operation = ?"
                params.append(operation)
            if start_date:
                query += " AND timestamp >= ?"
                params.append(start_date.isoformat())
            if end_date:
                query += " AND timestamp <= ?"
                params.append(end_date.isoformat())
            
            query += " ORDER BY timestamp DESC"
            cursor.execute(query, params)
            
            usages = []
            for row in cursor.fetchall():
                usages.append(TokenSummary(
                    session_id=row["session_id"],
                    agent_id=row["agent_id"],
                    model=row["model"],
                    provider=row["provider"],
                    operation=row["operation"],
                    prompt_tokens=row["prompt_tokens"],
                    completion_tokens=row["completion_tokens"],
                    total_tokens=row["total_tokens"],
                    cost_usd=row["cost_usd"],
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {}
                ))
            return usages
    
    def get_token_aggregation(self, session_id: Optional[str] = None,
                             group_by: str = "model") -> List[Dict[str, Any]]:
        """Get aggregated token usage statistics."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            valid_groups = ["model", "provider", "operation", "agent_id", "session_id"]
            if group_by not in valid_groups:
                group_by = "model"
            
            query = f"""
                SELECT {group_by}, 
                       SUM(prompt_tokens) as total_prompt_tokens,
                       SUM(completion_tokens) as total_completion_tokens,
                       SUM(total_tokens) as total_tokens,
                       SUM(cost_usd) as total_cost,
                       COUNT(*) as operation_count
                FROM token_usage
            """
            params = []
            
            if session_id:
                query += " WHERE session_id = ?"
                params.append(session_id)
            
            query += f" GROUP BY {group_by} ORDER BY total_tokens DESC"
            cursor.execute(query, params)
            
            results = []
            for row in cursor.fetchall():
                results.append(dict(row))
            return results
    
    # ==================== Validation Checkpoints ====================
    
    def save_validation(self, checkpoint: ValidationCheckpoint) -> None:
        """Save validation checkpoint."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO validation_checkpoints
                (checkpoint_id, session_id, agent_id, task_id, name, description, status,
                 validator, criteria, result, score, created_at, validated_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                checkpoint.checkpoint_id,
                checkpoint.session_id,
                checkpoint.agent_id,
                checkpoint.task_id,
                checkpoint.name,
                checkpoint.description,
                checkpoint.status.value,
                checkpoint.validator,
                json.dumps(checkpoint.criteria),
                json.dumps(checkpoint.result),
                checkpoint.score,
                checkpoint.created_at.isoformat(),
                checkpoint.validated_at.isoformat() if checkpoint.validated_at else None,
                json.dumps(checkpoint.metadata)
            ))
    
    def load_validation(self, checkpoint_id: str) -> Optional[ValidationCheckpoint]:
        """Load validation checkpoint by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM validation_checkpoints WHERE checkpoint_id = ?", (checkpoint_id,))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return ValidationCheckpoint(
                checkpoint_id=row["checkpoint_id"],
                session_id=row["session_id"],
                agent_id=row["agent_id"],
                task_id=row["task_id"],
                name=row["name"],
                description=row["description"],
                status=ValidationStatus(row["status"]),
                validator=row["validator"],
                criteria=json.loads(row["criteria"]) if row["criteria"] else {},
                result=json.loads(row["result"]) if row["result"] else {},
                score=row["score"],
                created_at=datetime.fromisoformat(row["created_at"]),
                validated_at=datetime.fromisoformat(row["validated_at"]) if row["validated_at"] else None,
                metadata=json.loads(row["metadata"]) if row["metadata"] else {}
            )
    
    def list_validations(self, session_id: str, agent_id: Optional[str] = None) -> List[ValidationCheckpoint]:
        """List validation checkpoints for a session."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            query = "SELECT * FROM validation_checkpoints WHERE session_id = ?"
            params = [session_id]
            
            if agent_id:
                query += " AND agent_id = ?"
                params.append(agent_id)
            
            query += " ORDER BY created_at"
            cursor.execute(query, params)
            
            validations = []
            for row in cursor.fetchall():
                validations.append(ValidationCheckpoint(
                    checkpoint_id=row["checkpoint_id"],
                    session_id=row["session_id"],
                    agent_id=row["agent_id"],
                    task_id=row["task_id"],
                    name=row["name"],
                    description=row["description"],
                    status=ValidationStatus(row["status"]),
                    validator=row["validator"],
                    criteria=json.loads(row["criteria"]) if row["criteria"] else {},
                    result=json.loads(row["result"]) if row["result"] else {},
                    score=row["score"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    validated_at=datetime.fromisoformat(row["validated_at"]) if row["validated_at"] else None,
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {}
                ))
            return validations
    
    # ==================== Cross Validations ====================
    
    def save_cross_validation(self, validation: CrossValidationRecord) -> None:
        """Save cross-validation record."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO cross_validations
                (validation_id, session_id, primary_agent_id, secondary_agent_id, task_id,
                 status, agreement_score, discrepancies, primary_result, secondary_result,
                 created_at, validated_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                validation.validation_id,
                validation.session_id,
                validation.primary_agent_id,
                validation.secondary_agent_id,
                validation.task_id,
                validation.status.value,
                validation.agreement_score,
                json.dumps(validation.discrepancies),
                json.dumps(validation.primary_result),
                json.dumps(validation.secondary_result),
                validation.created_at.isoformat(),
                validation.validated_at.isoformat() if validation.validated_at else None,
                json.dumps(validation.metadata)
            ))
    
    def load_cross_validation(self, validation_id: str) -> Optional[CrossValidationRecord]:
        """Load cross-validation by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM cross_validations WHERE validation_id = ?", (validation_id,))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return CrossValidationRecord(
                validation_id=row["validation_id"],
                session_id=row["session_id"],
                primary_agent_id=row["primary_agent_id"],
                secondary_agent_id=row["secondary_agent_id"],
                task_id=row["task_id"],
                status=CrossValidationStatus(row["status"]),
                agreement_score=row["agreement_score"],
                discrepancies=json.loads(row["discrepancies"]) if row["discrepancies"] else [],
                primary_result=json.loads(row["primary_result"]) if row["primary_result"] else {},
                secondary_result=json.loads(row["secondary_result"]) if row["secondary_result"] else {},
                created_at=datetime.fromisoformat(row["created_at"]),
                validated_at=datetime.fromisoformat(row["validated_at"]) if row["validated_at"] else None,
                metadata=json.loads(row["metadata"]) if row["metadata"] else {}
            )
    
    def list_cross_validations(self, session_id: str) -> List[CrossValidationRecord]:
        """List cross-validations for a session."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM cross_validations WHERE session_id = ? ORDER BY created_at", (session_id,))
            
            validations = []
            for row in cursor.fetchall():
                validations.append(CrossValidationRecord(
                    validation_id=row["validation_id"],
                    session_id=row["session_id"],
                    primary_agent_id=row["primary_agent_id"],
                    secondary_agent_id=row["secondary_agent_id"],
                    task_id=row["task_id"],
                    status=CrossValidationStatus(row["status"]),
                    agreement_score=row["agreement_score"],
                    discrepancies=json.loads(row["discrepancies"]) if row["discrepancies"] else [],
                    primary_result=json.loads(row["primary_result"]) if row["primary_result"] else {},
                    secondary_result=json.loads(row["secondary_result"]) if row["secondary_result"] else {},
                    created_at=datetime.fromisoformat(row["created_at"]),
                    validated_at=datetime.fromisoformat(row["validated_at"]) if row["validated_at"] else None,
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {}
                ))
            return validations
    
    # ==================== Audit Logs ====================
    
    def log_audit(self, entry: AuditLogEntry) -> None:
        """Log audit entry to SQLite (queryable)."""
        with self.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO audit_logs
                (log_id, session_id, agent_id, task_id, event_type, action, details, timestamp, user, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry.log_id,
                entry.session_id,
                entry.agent_id,
                entry.task_id,
                entry.event_type,
                entry.action,
                json.dumps(entry.details),
                entry.timestamp.isoformat(),
                entry.user,
                json.dumps(entry.metadata)
            ))
    
    def query_audit_logs(self, session_id: Optional[str] = None,
                        event_type: Optional[str] = None,
                        agent_id: Optional[str] = None,
                        start_date: Optional[datetime] = None,
                        end_date: Optional[datetime] = None,
                        limit: int = 100) -> List[AuditLogEntry]:
        """Query audit logs with filters."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            query = "SELECT * FROM audit_logs WHERE 1=1"
            params = []
            
            if session_id:
                query += " AND session_id = ?"
                params.append(session_id)
            if event_type:
                query += " AND event_type = ?"
                params.append(event_type)
            if agent_id:
                query += " AND agent_id = ?"
                params.append(agent_id)
            if start_date:
                query += " AND timestamp >= ?"
                params.append(start_date.isoformat())
            if end_date:
                query += " AND timestamp <= ?"
                params.append(end_date.isoformat())
            
            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)
            
            cursor.execute(query, params)
            
            entries = []
            for row in cursor.fetchall():
                entries.append(AuditLogEntry(
                    log_id=row["log_id"],
                    session_id=row["session_id"],
                    agent_id=row["agent_id"],
                    task_id=row["task_id"],
                    event_type=row["event_type"],
                    action=row["action"],
                    details=json.loads(row["details"]) if row["details"] else {},
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    user=row["user"],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {}
                ))
            return entries
    
    # ==================== Statistics ====================
    
    def get_stats(self) -> Dict[str, Any]:
        """Get overall database statistics."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            stats = {}
            
            # Session stats
            cursor.execute("SELECT COUNT(*) as total, SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) as active FROM sessions")
            row = cursor.fetchone()
            stats["total_sessions"] = row["total"]
            stats["active_sessions"] = row["active"]
            
            # Agent stats
            cursor.execute("SELECT COUNT(*) as total FROM agents")
            stats["total_agents"] = cursor.fetchone()["total"]
            
            # Task stats
            cursor.execute("SELECT COUNT(*) as total FROM tasks")
            stats["total_tasks"] = cursor.fetchone()["total"]
            
            # Token stats
            cursor.execute("SELECT SUM(total_tokens) as total_tokens, SUM(cost_usd) as total_cost_usd FROM token_usage")
            row = cursor.fetchone()
            stats["total_tokens"] = row["total_tokens"] or 0
            stats["total_cost_usd"] = row["total_cost_usd"] or 0.0
            
            # Validation stats
            cursor.execute("SELECT COUNT(*) as total FROM validation_checkpoints")
            stats["total_validations"] = cursor.fetchone()["total"]
            
            cursor.execute("SELECT COUNT(*) as total FROM cross_validations")
            stats["total_cross_validations"] = cursor.fetchone()["total"]
            
            return stats
    
    def close(self) -> None:
        """Close any open connections (no-op for this implementation)."""
        pass