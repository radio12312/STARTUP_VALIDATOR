"""File-based storage for human-readable session data."""

import os
import json
import jsonlines
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import uuid4

from .schemas import (
    SessionManifest, AgentRecord, TaskRecord, TokenSummary,
    ValidationCheckpoint, CrossValidationRecord, AuditLogEntry,
    SessionStatus, TaskStatus, ValidationStatus, CrossValidationStatus
)


class FileStore:
    """File-based storage using markdown, JSON, and JSONL formats."""
    
    def __init__(self, base_path: str = "./workspace", format: str = "markdown"):
        self.base_path = Path(base_path)
        self.format = format
        self.sessions_dir = self.base_path / "sessions"
        self.audit_dir = self.base_path / "audit"
        self.artifacts_dir = self.base_path / "artifacts"
        
        # Create directories
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_session_dir(self, session_id: str) -> Path:
        """Get session directory path."""
        session_dir = self.sessions_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir
    
    def _get_agent_dir(self, session_id: str, agent_id: str) -> Path:
        """Get agent directory path within session."""
        agent_dir = self._get_session_dir(session_id) / "agents" / agent_id
        agent_dir.mkdir(parents=True, exist_ok=True)
        return agent_dir
    
    def _get_task_dir(self, session_id: str, task_id: str) -> Path:
        """Get task directory path within session."""
        task_dir = self._get_session_dir(session_id) / "tasks" / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        return task_dir
    
    # ==================== Session Manifest ====================
    
    def save_session_manifest(self, manifest: SessionManifest) -> None:
        """Save session manifest as JSON."""
        session_dir = self._get_session_dir(manifest.session_id)
        manifest_path = session_dir / "manifest.json"
        
        # Update timestamp
        manifest.updated_at = datetime.utcnow()
        
        with open(manifest_path, "w") as f:
            json.dump(manifest.model_dump(mode="json"), f, indent=2, default=str)
        
        # Also save as markdown for human readability
        if self.format == "markdown":
            self._save_session_markdown(manifest)
    
    def _save_session_markdown(self, manifest: SessionManifest) -> None:
        """Save session manifest as markdown."""
        session_dir = self._get_session_dir(manifest.session_id)
        md_path = session_dir / "manifest.md"
        
        content = f"""# Session Manifest: {manifest.name}

**Session ID:** {manifest.session_id}
**Status:** {manifest.status.value}
**Created:** {manifest.created_at.isoformat()}
**Updated:** {manifest.updated_at.isoformat()}
**Completed:** {manifest.completed_at.isoformat() if manifest.completed_at else "N/A"}

## Description
{manifest.description or "No description provided."}

## Tags
{", ".join(manifest.tags) if manifest.tags else "None"}

## Statistics
- **Agents:** {manifest.agent_count}
- **Tasks:** {manifest.task_count}
- **Total Tokens:** {manifest.total_tokens:,}
- **Total Cost:** ${manifest.total_cost_usd:.4f}

## Metadata
```json
{json.dumps(manifest.metadata, indent=2, default=str)}
```
"""
        with open(md_path, "w") as f:
            f.write(content)
    
    def load_session_manifest(self, session_id: str) -> Optional[SessionManifest]:
        """Load session manifest from JSON."""
        manifest_path = self._get_session_dir(session_id) / "manifest.json"
        if not manifest_path.exists():
            return None
        
        with open(manifest_path, "r") as f:
            data = json.load(f)
        
        return SessionManifest(**data)
    
    def list_sessions(self) -> List[SessionManifest]:
        """List all session manifests."""
        sessions = []
        for session_dir in self.sessions_dir.iterdir():
            if session_dir.is_dir():
                manifest = self.load_session_manifest(session_dir.name)
                if manifest:
                    sessions.append(manifest)
        return sorted(sessions, key=lambda s: s.created_at, reverse=True)
    
    # ==================== Agent Records ====================
    
    def save_agent_record(self, record: AgentRecord) -> None:
        """Save agent record as JSON."""
        agent_dir = self._get_agent_dir(record.session_id, record.agent_id)
        record_path = agent_dir / "record.json"
        
        with open(record_path, "w") as f:
            json.dump(record.model_dump(mode="json"), f, indent=2, default=str)
        
        # Save agent context as markdown
        if self.format == "markdown" and record.metadata.get("context"):
            self._save_agent_context_markdown(record)
    
    def _save_agent_context_markdown(self, record: AgentRecord) -> None:
        """Save agent context as markdown."""
        agent_dir = self._get_agent_dir(record.session_id, record.agent_id)
        md_path = agent_dir / "context.md"
        
        content = f"""# Agent Context: {record.name}

**Agent ID:** {record.agent_id}
**Role:** {record.role.value}
**Model:** {record.model} ({record.provider})
**Status:** {record.status}
**Tokens Used:** {record.tokens_used:,}
**Cost:** ${record.cost_usd:.4f}

## System Prompt
{record.system_prompt or "No system prompt."}

## Context
{record.metadata.get("context", "No context saved.")}

## Metadata
```json
{json.dumps(record.metadata, indent=2, default=str)}
"""
        with open(md_path, "w") as f:
            f.write(content)
    
    def load_agent_record(self, session_id: str, agent_id: str) -> Optional[AgentRecord]:
        """Load agent record from JSON."""
        record_path = self._get_agent_dir(session_id, agent_id) / "record.json"
        if not record_path.exists():
            return None
        
        with open(record_path, "r") as f:
            data = json.load(f)
        
        return AgentRecord(**data)
    
    def list_agent_records(self, session_id: str) -> List[AgentRecord]:
        """List all agent records for a session."""
        agents = []
        agents_dir = self._get_session_dir(session_id) / "agents"
        if not agents_dir.exists():
            return agents
        
        for agent_dir in agents_dir.iterdir():
            if agent_dir.is_dir():
                record = self.load_agent_record(session_id, agent_dir.name)
                if record:
                    agents.append(record)
        return agents
    
    # ==================== Task Records ====================
    
    def save_task_record(self, record: TaskRecord) -> None:
        """Save task record as JSON."""
        task_dir = self._get_task_dir(record.session_id, record.task_id)
        record_path = task_dir / "record.json"
        
        with open(record_path, "w") as f:
            json.dump(record.model_dump(mode="json"), f, indent=2, default=str)
        
        # Save task input/output as markdown
        if self.format == "markdown":
            self._save_task_markdown(record)
    
    def _save_task_markdown(self, record: TaskRecord) -> None:
        """Save task as markdown."""
        task_dir = self._get_task_dir(record.session_id, record.task_id)
        md_path = task_dir / "task.md"
        
        content = f"""# Task: {record.name}

**Task ID:** {record.task_id}
**Session ID:** {record.session_id}
**Agent ID:** {record.agent_id or "N/A"}
**Type:** {record.task_type}
**Status:** {record.status.value}
**Created:** {record.created_at.isoformat()}
**Started:** {record.started_at.isoformat() if record.started_at else "N/A"}
**Completed:** {record.completed_at.isoformat() if record.completed_at else "N/A"}
**Tokens Used:** {record.tokens_used:,}
**Cost:** ${record.cost_usd:.4f}
**Retries:** {record.retry_count}

## Description
{record.description or "No description."}

## Input Data
```json
{json.dumps(record.input_data, indent=2, default=str)}
```

## Output Data
```json
{json.dumps(record.output_data, indent=2, default=str)}
```

## Error
{record.error or "None"}

## Metadata
```json
{json.dumps(record.metadata, indent=2, default=str)}
"""
        with open(md_path, "w") as f:
            f.write(content)
    
    def load_task_record(self, session_id: str, task_id: str) -> Optional[TaskRecord]:
        """Load task record from JSON."""
        record_path = self._get_task_dir(session_id, task_id) / "record.json"
        if not record_path.exists():
            return None
        
        with open(record_path, "r") as f:
            data = json.load(f)
        
        return TaskRecord(**data)
    
    def list_task_records(self, session_id: str) -> List[TaskRecord]:
        """List all task records for a session."""
        tasks = []
        tasks_dir = self._get_session_dir(session_id) / "tasks"
        if not tasks_dir.exists():
            return tasks
        
        for task_dir in tasks_dir.iterdir():
            if task_dir.is_dir():
                record = self.load_task_record(session_id, task_dir.name)
                if record:
                    tasks.append(record)
        return tasks
    
    # ==================== Token Usage ====================
    
    def save_token_usage(self, usage: TokenSummary) -> None:
        """Append token usage to JSONL file."""
        session_dir = self._get_session_dir(usage.session_id) if usage.session_id else self.base_path
        token_file = session_dir / "token_usage.jsonl"
        
        with jsonlines.open(token_file, mode="a") as writer:
            writer.write(usage.model_dump(mode="json"))
    
    def load_token_usage(self, session_id: str) -> List[TokenSummary]:
        """Load token usage from JSONL file."""
        token_file = self._get_session_dir(session_id) / "token_usage.jsonl"
        if not token_file.exists():
            return []
        
        usages = []
        with jsonlines.open(token_file, mode="r") as reader:
            for obj in reader:
                usages.append(TokenSummary(**obj))
        return usages
    
    # ==================== Validation Checkpoints ====================
    
    def save_validation_checkpoint(self, checkpoint: ValidationCheckpoint) -> None:
        """Save validation checkpoint as JSON."""
        session_dir = self._get_session_dir(checkpoint.session_id)
        validations_dir = session_dir / "validations"
        validations_dir.mkdir(parents=True, exist_ok=True)
        
        checkpoint_path = validations_dir / f"{checkpoint.checkpoint_id}.json"
        
        with open(checkpoint_path, "w") as f:
            json.dump(checkpoint.model_dump(mode="json"), f, indent=2, default=str)
    
    def load_validation_checkpoint(self, session_id: str, checkpoint_id: str) -> Optional[ValidationCheckpoint]:
        """Load validation checkpoint from JSON."""
        checkpoint_path = self._get_session_dir(session_id) / "validations" / f"{checkpoint_id}.json"
        if not checkpoint_path.exists():
            return None
        
        with open(checkpoint_path, "r") as f:
            data = json.load(f)
        
        return ValidationCheckpoint(**data)
    
    def list_validation_checkpoints(self, session_id: str) -> List[ValidationCheckpoint]:
        """List all validation checkpoints for a session."""
        checkpoints = []
        validations_dir = self._get_session_dir(session_id) / "validations"
        if not validations_dir.exists():
            return checkpoints
        
        for cp_file in validations_dir.glob("*.json"):
            with open(cp_file, "r") as f:
                data = json.load(f)
            checkpoints.append(ValidationCheckpoint(**data))
        return checkpoints
    
    # ==================== Cross Validations ====================
    
    def save_cross_validation(self, validation: CrossValidationRecord) -> None:
        """Save cross-validation as JSON."""
        session_dir = self._get_session_dir(validation.session_id)
        cross_validations_dir = session_dir / "cross_validations"
        cross_validations_dir.mkdir(parents=True, exist_ok=True)
        
        validation_path = cross_validations_dir / f"{validation.validation_id}.json"
        
        with open(validation_path, "w") as f:
            json.dump(validation.model_dump(mode="json"), f, indent=2, default=str)
    
    def load_cross_validation(self, session_id: str, validation_id: str) -> Optional[CrossValidationRecord]:
        """Load cross-validation from JSON."""
        validation_path = self._get_session_dir(session_id) / "cross_validations" / f"{validation_id}.json"
        if not validation_path.exists():
            return None
        
        with open(validation_path, "r") as f:
            data = json.load(f)
        
        return CrossValidationRecord(**data)
    
    def list_cross_validations(self, session_id: str) -> List[CrossValidationRecord]:
        """List all cross-validations for a session."""
        validations = []
        cross_validations_dir = self._get_session_dir(session_id) / "cross_validations"
        if not cross_validations_dir.exists():
            return validations
        
        for val_file in cross_validations_dir.glob("*.json"):
            with open(val_file, "r") as f:
                data = json.load(f)
            validations.append(CrossValidationRecord(**data))
        return validations
    
    # ==================== Audit Logging ====================
    
    def log_audit(self, entry: AuditLogEntry) -> None:
        """Append audit entry to JSONL file (immutable trail)."""
        audit_file = self.audit_dir / f"audit_{entry.session_id}.jsonl"
        
        with jsonlines.open(audit_file, mode="a") as writer:
            writer.write(entry.model_dump(mode="json"))
        
        # Also log to global audit file
        global_audit_file = self.audit_dir / "audit_global.jsonl"
        with jsonlines.open(global_audit_file, mode="a") as writer:
            writer.write(entry.model_dump(mode="json"))
    
    def load_audit_log(self, session_id: Optional[str] = None) -> List[AuditLogEntry]:
        """Load audit log entries."""
        entries = []
        
        if session_id:
            audit_file = self.audit_dir / f"audit_{session_id}.jsonl"
            if audit_file.exists():
                with jsonlines.open(audit_file, mode="r") as reader:
                    for obj in reader:
                        entries.append(AuditLogEntry(**obj))
        else:
            # Load from global audit
            global_audit_file = self.audit_dir / "audit_global.jsonl"
            if global_audit_file.exists():
                with jsonlines.open(global_audit_file, mode="r") as reader:
                    for obj in reader:
                        entries.append(AuditLogEntry(**obj))
        
        return sorted(entries, key=lambda e: e.timestamp)
    
    # ==================== Artifacts ====================
    
    def save_artifact(self, session_id: str, name: str, content: bytes, metadata: Optional[Dict[str, Any]] = None) -> str:
        """Save binary artifact."""
        artifact_dir = self._get_session_dir(session_id) / "artifacts"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        
        artifact_id = str(uuid4())
        artifact_path = artifact_dir / f"{artifact_id}_{name}"
        
        with open(artifact_path, "wb") as f:
            f.write(content)
        
        # Save metadata
        if metadata:
            meta_path = artifact_dir / f"{artifact_id}_{name}.meta.json"
            with open(meta_path, "w") as f:
                json.dump(metadata, f, indent=2, default=str)
        
        return artifact_id
    
    def load_artifact(self, session_id: str, artifact_id: str) -> Optional[bytes]:
        """Load binary artifact."""
        artifact_dir = self._get_session_dir(session_id) / "artifacts"
        
        for artifact_path in artifact_dir.glob(f"{artifact_id}_*"):
            if not artifact_path.name.endswith(".meta.json"):
                with open(artifact_path, "rb") as f:
                    return f.read()
        return None
    
    def list_artifacts(self, session_id: str) -> List[Dict[str, Any]]:
        """List all artifacts for a session."""
        artifacts = []
        artifact_dir = self._get_session_dir(session_id) / "artifacts"
        if not artifact_dir.exists():
            return artifacts
        
        for artifact_path in artifact_dir.iterdir():
            if artifact_path.is_file() and not artifact_path.name.endswith(".meta.json"):
                meta_path = artifact_dir / f"{artifact_path.name}.meta.json"
                metadata = {}
                if meta_path.exists():
                    with open(meta_path, "r") as f:
                        metadata = json.load(f)
                
                artifacts.append({
                    "id": artifact_path.name.split("_")[0],
                    "name": "_".join(artifact_path.name.split("_")[1:]),
                    "path": str(artifact_path),
                    "size": artifact_path.stat().st_size,
                    "metadata": metadata
                })
        return artifacts
    
    # ==================== Context Management ====================
    
    def save_context(self, session_id: str, agent_id: str, context: str, context_type: str = "general") -> None:
        """Save agent context as markdown file."""
        agent_dir = self._get_agent_dir(session_id, agent_id)
        context_path = agent_dir / f"context_{context_type}.md"
        
        content = f"""# Context: {context_type}

**Agent:** {agent_id}
**Session:** {session_id}
**Saved:** {datetime.utcnow().isoformat()}

---

{context}
"""
        with open(context_path, "w") as f:
            f.write(content)
    
    def load_context(self, session_id: str, agent_id: str, context_type: str = "general") -> Optional[str]:
        """Load agent context from markdown file."""
        agent_dir = self._get_agent_dir(session_id, agent_id)
        context_path = agent_dir / f"context_{context_type}.md"
        
        if not context_path.exists():
            return None
        
        with open(context_path, "r") as f:
            return f.read()
    
    def list_contexts(self, session_id: str, agent_id: str) -> List[str]:
        """List available context types for an agent."""
        agent_dir = self._get_agent_dir(session_id, agent_id)
        contexts = []
        
        for ctx_file in agent_dir.glob("context_*.md"):
            context_type = ctx_file.stem.replace("context_", "")
            contexts.append(context_type)
        
        return contexts