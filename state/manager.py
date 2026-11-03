"""Unified State Manager combining file, SQLite, and vector stores."""

from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import uuid4

from .schemas import (
    SessionManifest, AgentRecord, TaskRecord, TokenSummary,
    ValidationCheckpoint, CrossValidationRecord, AuditLogEntry,
    SearchResult, ReliabilityReport, StateStats, VectorDocument,
    SessionStatus, TaskStatus, ValidationStatus, CrossValidationStatus, AgentRole
)
from .file_store import FileStore
from .sqlite_store import SqliteStore
from .vector_store import VectorStore


class StateManager:
    """Unified state manager with intelligent routing between stores."""
    
    def __init__(
        self,
        file_store: Optional[FileStore] = None,
        sqlite_store: Optional[SqliteStore] = None,
        vector_store: Optional[VectorStore] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        self.config = config or {}
        
        # Initialize stores
        self.file_store = file_store or FileStore(
            base_path=self.config.get("file_based", {}).get("base_path", "./workspace"),
            format=self.config.get("file_based", {}).get("format", "markdown")
        )
        
        self.sqlite_store = sqlite_store or SqliteStore(
            db_path=self.config.get("sqlite", {}).get("path", "./workspace/state.db")
        )
        
        self.vector_store = vector_store or VectorStore(
            persist_path=self.config.get("vector_db", {}).get("path", "./workspace/chroma_db"),
            embedding_model=self.config.get("vector_db", {}).get("embedding_model", "all-MiniLM-L6-v2")
        )
        
        # Track current session
        self._current_session_id: Optional[str] = None
    
    # ==================== Session Management ====================
    
    def create_session(
        self,
        name: str,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SessionManifest:
        """Create a new session."""
        manifest = SessionManifest(
            name=name,
            description=description,
            tags=tags or [],
            metadata=metadata or {}
        )
        
        # Save to all stores
        self.file_store.save_session_manifest(manifest)
        self.sqlite_store.save_session(manifest)
        
        # Save initial context to vector store
        if description:
            self.vector_store.save_session_context(
                session_id=manifest.session_id,
                context=f"Session: {name}\nDescription: {description}",
                context_type="initial"
            )
        
        # Audit log
        self._audit(
            session_id=manifest.session_id,
            event_type="session",
            action="created",
            details={"name": name, "description": description}
        )
        
        self._current_session_id = manifest.session_id
        return manifest
    
    def get_session(self, session_id: str) -> Optional[SessionManifest]:
        """Get session manifest (prefers SQLite for structured queries)."""
        return self.sqlite_store.load_session(session_id)
    
    def update_session(self, manifest: SessionManifest) -> None:
        """Update session manifest."""
        self.file_store.save_session_manifest(manifest)
        self.sqlite_store.save_session(manifest)
    
    def set_current_session(self, session_id: str) -> bool:
        """Set the current active session."""
        manifest = self.get_session(session_id)
        if manifest:
            self._current_session_id = session_id
            return True
        return False
    
    def get_current_session(self) -> Optional[SessionManifest]:
        """Get current session manifest."""
        if self._current_session_id:
            return self.get_session(self._current_session_id)
        return None
    
    def list_sessions(self, status: Optional[SessionStatus] = None) -> List[SessionManifest]:
        """List all sessions."""
        return self.sqlite_store.list_sessions(status=status)
    
    def complete_session(self, session_id: str) -> None:
        """Mark session as completed."""
        manifest = self.get_session(session_id)
        if manifest:
            manifest.status = SessionStatus.COMPLETED
            manifest.completed_at = datetime.utcnow()
            self.update_session(manifest)
            self._audit(session_id, "session", "completed", {})
    
    def archive_session(self, session_id: str) -> None:
        """Archive a session."""
        manifest = self.get_session(session_id)
        if manifest:
            manifest.status = SessionStatus.ARCHIVED
            self.update_session(manifest)
            self._audit(session_id, "session", "archived", {})
    
    # ==================== Agent Management ====================
    
    def create_agent(
        self,
        session_id: str,
        role: AgentRole,
        name: str,
        model: str,
        provider: str,
        system_prompt: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> AgentRecord:
        """Create a new agent record."""
        record = AgentRecord(
            session_id=session_id,
            role=role,
            name=name,
            model=model,
            provider=provider,
            system_prompt=system_prompt,
            metadata=metadata or {}
        )
        
        # Save to file and SQLite
        self.file_store.save_agent_record(record)
        self.sqlite_store.save_agent(record)
        
        # Update session agent count
        session = self.get_session(session_id)
        if session:
            session.agent_count += 1
            self.update_session(session)
        
        # Save system prompt to vector store for retrieval
        if system_prompt:
            self.vector_store.save_agent_memory(
                session_id=session_id,
                agent_id=record.agent_id,
                memory=system_prompt,
                memory_type="system_prompt",
                importance=1.0
            )
        
        self._audit(session_id, "agent", "created", {
            "agent_id": record.agent_id,
            "role": role.value,
            "model": model
        }, agent_id=record.agent_id)
        
        return record
    
    def get_agent(self, session_id: str, agent_id: str) -> Optional[AgentRecord]:
        """Get agent record."""
        return self.sqlite_store.load_agent(agent_id)
    
    def update_agent(self, record: AgentRecord) -> None:
        """Update agent record."""
        self.file_store.save_agent_record(record)
        self.sqlite_store.save_agent(record)
    
    def list_agents(self, session_id: str) -> List[AgentRecord]:
        """List all agents for a session."""
        return self.sqlite_store.list_agents(session_id)
    
    def start_agent(self, session_id: str, agent_id: str) -> None:
        """Mark agent as started."""
        record = self.get_agent(session_id, agent_id)
        if record:
            record.status = "running"
            record.started_at = datetime.utcnow()
            self.update_agent(record)
    
    def complete_agent(self, session_id: str, agent_id: str) -> None:
        """Mark agent as completed."""
        record = self.get_agent(session_id, agent_id)
        if record:
            record.status = "completed"
            record.completed_at = datetime.utcnow()
            self.update_agent(record)
    
    # ==================== Task Management ====================
    
    def create_task(
        self,
        session_id: str,
        name: str,
        description: Optional[str] = None,
        task_type: str = "general",
        agent_id: Optional[str] = None,
        input_data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> TaskRecord:
        """Create a new task record."""
        record = TaskRecord(
            session_id=session_id,
            agent_id=agent_id,
            name=name,
            description=description,
            task_type=task_type,
            input_data=input_data or {},
            metadata=metadata or {}
        )
        
        # Save to file and SQLite
        self.file_store.save_task_record(record)
        self.sqlite_store.save_task(record)
        
        # Update session task count
        session = self.get_session(session_id)
        if session:
            session.task_count += 1
            self.update_session(session)
        
        self._audit(session_id, "task", "created", {
            "task_id": record.task_id,
            "name": name,
            "agent_id": agent_id
        }, agent_id=agent_id, task_id=record.task_id)
        
        return record
    
    def get_task(self, session_id: str, task_id: str) -> Optional[TaskRecord]:
        """Get task record."""
        return self.sqlite_store.load_task(task_id)
    
    def update_task(self, record: TaskRecord) -> None:
        """Update task record."""
        self.file_store.save_task_record(record)
        self.sqlite_store.save_task(record)
    
    def list_tasks(
        self,
        session_id: str,
        agent_id: Optional[str] = None,
        status: Optional[TaskStatus] = None
    ) -> List[TaskRecord]:
        """List tasks for a session."""
        return self.sqlite_store.list_tasks(session_id, agent_id, status)
    
    def start_task(self, session_id: str, task_id: str) -> None:
        """Mark task as started."""
        record = self.get_task(session_id, task_id)
        if record:
            record.status = TaskStatus.RUNNING
            record.started_at = datetime.utcnow()
            self.update_task(record)
    
    def complete_task(
        self,
        session_id: str,
        task_id: str,
        output_data: Optional[Dict[str, Any]] = None,
        tokens_used: int = 0,
        cost_usd: float = 0.0
    ) -> None:
        """Mark task as completed with results."""
        record = self.get_task(session_id, task_id)
        if record:
            record.status = TaskStatus.COMPLETED
            record.completed_at = datetime.utcnow()
            if output_data:
                record.output_data = output_data
            record.tokens_used = tokens_used
            record.cost_usd = cost_usd
            self.update_task(record)
            
            # Save output to vector store for knowledge retrieval
            if output_data:
                self.vector_store.save_agent_memory(
                    session_id=session_id,
                    agent_id=record.agent_id or "",
                    memory=json.dumps(output_data),
                    memory_type="task_output",
                    importance=0.8
                )
    
    def fail_task(self, session_id: str, task_id: str, error: str) -> None:
        """Mark task as failed."""
        record = self.get_task(session_id, task_id)
        if record:
            record.status = TaskStatus.FAILED
            record.completed_at = datetime.utcnow()
            record.error = error
            self.update_task(record)
    
    # ==================== Token Usage ====================
    
    def log_token_usage(
        self,
        model: str,
        provider: str,
        operation: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        cost_usd: float,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> TokenSummary:
        """Log token usage to all stores."""
        usage = TokenSummary(
            session_id=session_id or self._current_session_id,
            agent_id=agent_id,
            model=model,
            provider=provider,
            operation=operation,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            metadata=metadata or {}
        )
        
        # Save to file (JSONL for immutable trail) and SQLite (for queries)
        if usage.session_id:
            self.file_store.save_token_usage(usage)
        self.sqlite_store.save_token_usage(usage)
        
        # Update session totals
        if usage.session_id:
            session = self.get_session(usage.session_id)
            if session:
                session.total_tokens += total_tokens
                session.total_cost_usd += cost_usd
                self.update_session(session)
        
        return usage
    
    def get_token_usage(
        self,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        **filters
    ) -> List[TokenSummary]:
        """Query token usage (uses SQLite for structured queries)."""
        return self.sqlite_store.get_token_usage(
            session_id=session_id,
            agent_id=agent_id,
            **filters
        )
    
    def get_token_aggregation(
        self,
        session_id: Optional[str] = None,
        group_by: str = "model"
    ) -> List[Dict[str, Any]]:
        """Get aggregated token statistics."""
        return self.sqlite_store.get_token_aggregation(session_id, group_by)
    
    # ==================== Validation ====================
    
    def create_validation(
        self,
        session_id: str,
        name: str,
        validator: str,
        criteria: Dict[str, Any],
        agent_id: Optional[str] = None,
        task_id: Optional[str] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ValidationCheckpoint:
        """Create a validation checkpoint."""
        checkpoint = ValidationCheckpoint(
            session_id=session_id,
            agent_id=agent_id,
            task_id=task_id,
            name=name,
            description=description,
            validator=validator,
            criteria=criteria,
            metadata=metadata or {}
        )
        
        # Save to file and SQLite
        self.file_store.save_validation_checkpoint(checkpoint)
        self.sqlite_store.save_validation(checkpoint)
        
        # Save to vector store for semantic search
        self.vector_store.save_validation_result(
            session_id=session_id,
            agent_id=agent_id or "",
            validation_name=name,
            result=criteria,
            status="pending",
            metadata=metadata
        )
        
        self._audit(session_id, "validation", "created", {
            "checkpoint_id": checkpoint.checkpoint_id,
            "name": name,
            "validator": validator
        }, agent_id=agent_id, task_id=task_id)
        
        return checkpoint
    
    def update_validation(
        self,
        checkpoint: ValidationCheckpoint,
        status: ValidationStatus,
        result: Dict[str, Any],
        score: Optional[float] = None
    ) -> None:
        """Update validation checkpoint with results."""
        checkpoint.status = status
        checkpoint.result = result
        checkpoint.score = score
        checkpoint.validated_at = datetime.utcnow()
        
        self.file_store.save_validation_checkpoint(checkpoint)
        self.sqlite_store.save_validation(checkpoint)
        
        # Update vector store
        self.vector_store.save_validation_result(
            session_id=checkpoint.session_id,
            agent_id=checkpoint.agent_id or "",
            validation_name=checkpoint.name,
            result=result,
            status=status.value,
            score=score
        )
        
        self._audit(
            checkpoint.session_id,
            "validation",
            "updated",
            {"checkpoint_id": checkpoint.checkpoint_id, "status": status.value, "score": score},
            agent_id=checkpoint.agent_id,
            task_id=checkpoint.task_id
        )
    
    def get_validation(self, session_id: str, checkpoint_id: str) -> Optional[ValidationCheckpoint]:
        """Get validation checkpoint."""
        return self.sqlite_store.load_validation(checkpoint_id)
    
    def list_validations(self, session_id: str, agent_id: Optional[str] = None) -> List[ValidationCheckpoint]:
        """List validation checkpoints."""
        return self.sqlite_store.list_validations(session_id, agent_id)
    
    # ==================== Cross Validation ====================
    
    def create_cross_validation(
        self,
        session_id: str,
        primary_agent_id: str,
        secondary_agent_id: str,
        task_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> CrossValidationRecord:
        """Create a cross-validation record."""
        validation = CrossValidationRecord(
            session_id=session_id,
            primary_agent_id=primary_agent_id,
            secondary_agent_id=secondary_agent_id,
            task_id=task_id,
            metadata=metadata or {}
        )
        
        self.file_store.save_cross_validation(validation)
        self.sqlite_store.save_cross_validation(validation)
        
        self._audit(session_id, "cross_validation", "created", {
            "validation_id": validation.validation_id,
            "primary_agent": primary_agent_id,
            "secondary_agent": secondary_agent_id
        })
        
        return validation
    
    def update_cross_validation(
        self,
        validation: CrossValidationRecord,
        status: CrossValidationStatus,
        agreement_score: Optional[float],
        discrepancies: List[Dict[str, Any]],
        primary_result: Dict[str, Any],
        secondary_result: Dict[str, Any]
    ) -> None:
        """Update cross-validation with results."""
        validation.status = status
        validation.agreement_score = agreement_score
        validation.discrepancies = discrepancies
        validation.primary_result = primary_result
        validation.secondary_result = secondary_result
        validation.validated_at = datetime.utcnow()
        
        self.file_store.save_cross_validation(validation)
        self.sqlite_store.save_cross_validation(validation)
        
        self._audit(
            validation.session_id,
            "cross_validation",
            "updated",
            {
                "validation_id": validation.validation_id,
                "status": status.value,
                "agreement_score": agreement_score
            }
        )
    
    def list_cross_validations(self, session_id: str) -> List[CrossValidationRecord]:
        """List cross-validations for a session."""
        return self.sqlite_store.list_cross_validations(session_id)
    
    # ==================== Knowledge & Search ====================
    
    def save_research_finding(
        self,
        session_id: str,
        agent_id: str,
        finding: str,
        source: str,
        topic: str,
        confidence: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save a research finding to vector store."""
        return self.vector_store.save_research_finding(
            session_id=session_id,
            agent_id=agent_id,
            finding=finding,
            source=source,
            topic=topic,
            confidence=confidence,
            metadata=metadata
        )
    
    def save_agent_memory(
        self,
        session_id: str,
        agent_id: str,
        memory: str,
        memory_type: str = "general",
        importance: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save agent memory to vector store."""
        return self.vector_store.save_agent_memory(
            session_id=session_id,
            agent_id=agent_id,
            memory=memory,
            memory_type=memory_type,
            importance=importance,
            metadata=metadata
        )
    
    def search_knowledge(
        self,
        query: str,
        session_id: Optional[str] = None,
        collections: Optional[List[str]] = None,
        n_results: int = 10
    ) -> Dict[str, List[SearchResult]]:
        """Search across vector collections for knowledge retrieval."""
        return self.vector_store.search_across_collections(
            query=query,
            collections=collections,
            n_results_per_collection=n_results,
            session_id=session_id
        )
    
    def search_session_knowledge(
        self,
        query: str,
        session_id: str,
        n_results: int = 10
    ) -> List[SearchResult]:
        """Search within a specific session's knowledge."""
        results = []
        for collection in self.vector_store.DEFAULT_COLLECTIONS:
            results.extend(self.vector_store.search(
                collection=collection,
                query=query,
                n_results=n_results,
                session_id=session_id
            ))
        
        # Sort by score descending
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:n_results]
    
    def search_cross_session(
        self,
        query: str,
        n_results: int = 10
    ) -> List[SearchResult]:
        """Search across all sessions for shared knowledge."""
        results = []
        for collection in self.vector_store.DEFAULT_COLLECTIONS:
            results.extend(self.vector_store.search(
                collection=collection,
                query=query,
                n_results=n_results
            ))
        
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:n_results]
    
    # ==================== Audit Logging ====================
    
    def _audit(
        self,
        session_id: str,
        event_type: str,
        action: str,
        details: Dict[str, Any],
        agent_id: Optional[str] = None,
        task_id: Optional[str] = None,
        user: Optional[str] = None
    ) -> None:
        """Log audit entry to both stores."""
        entry = AuditLogEntry(
            session_id=session_id,
            agent_id=agent_id,
            task_id=task_id,
            event_type=event_type,
            action=action,
            details=details,
            user=user
        )
        
        # Save to both file (immutable JSONL) and SQLite (queryable)
        self.file_store.log_audit(entry)
        self.sqlite_store.log_audit(entry)
    
    def get_audit_log(
        self,
        session_id: Optional[str] = None,
        event_type: Optional[str] = None,
        agent_id: Optional[str] = None,
        limit: int = 100
    ) -> List[AuditLogEntry]:
        """Query audit logs (uses SQLite for structured queries)."""
        return self.sqlite_store.query_audit_logs(
            session_id=session_id,
            event_type=event_type,
            agent_id=agent_id,
            limit=limit
        )
    
    def get_audit_trail(self, session_id: str) -> List[AuditLogEntry]:
        """Get complete immutable audit trail for a session (from file store)."""
        return self.file_store.load_audit_log(session_id)
    
    # ==================== Context Management ====================
    
    def save_context(
        self,
        session_id: str,
        agent_id: str,
        context: str,
        context_type: str = "general"
    ) -> None:
        """Save agent context to file store (human-readable)."""
        self.file_store.save_context(session_id, agent_id, context, context_type)
        
        # Also save to vector store for semantic search
        self.vector_store.save_agent_memory(
            session_id=session_id,
            agent_id=agent_id,
            memory=context,
            memory_type=context_type,
            importance=0.9
        )
    
    def load_context(
        self,
        session_id: str,
        agent_id: str,
        context_type: str = "general"
    ) -> Optional[str]:
        """Load agent context from file store."""
        return self.file_store.load_context(session_id, agent_id, context_type)
    
    def save_session_context(
        self,
        session_id: str,
        context: str,
        context_type: str = "summary",
        agent_id: Optional[str] = None
    ) -> str:
        """Save session-level context to vector store."""
        return self.vector_store.save_session_context(
            session_id=session_id,
            context=context,
            context_type=context_type,
            agent_id=agent_id
        )
    
    # ==================== Artifacts ====================
    
    def save_artifact(
        self,
        session_id: str,
        name: str,
        content: bytes,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save binary artifact to file store."""
        return self.file_store.save_artifact(session_id, name, content, metadata)
    
    def load_artifact(self, session_id: str, artifact_id: str) -> Optional[bytes]:
        """Load binary artifact from file store."""
        return self.file_store.load_artifact(session_id, artifact_id)
    
    def list_artifacts(self, session_id: str) -> List[Dict[str, Any]]:
        """List artifacts for a session."""
        return self.file_store.list_artifacts(session_id)
    
    # ==================== Reliability Report ====================
    
    def generate_reliability_report(self, session_id: str) -> ReliabilityReport:
        """Generate a reliability report for a session."""
        validations = self.list_validations(session_id)
        cross_validations = self.list_cross_validations(session_id)
        agents = self.list_agents(session_id)
        
        total_validations = len(validations)
        passed_validations = sum(1 for v in validations if v.status == ValidationStatus.PASSED)
        failed_validations = sum(1 for v in validations if v.status == ValidationStatus.FAILED)
        warning_validations = sum(1 for v in validations if v.status == ValidationStatus.WARNING)
        
        total_cross_validations = len(cross_validations)
        consistent_cross_validations = sum(
            1 for v in cross_validations if v.status == CrossValidationStatus.CONSISTENT
        )
        inconsistent_cross_validations = sum(
            1 for v in cross_validations if v.status == CrossValidationStatus.INCONSISTENT
        )
        
        # Calculate overall reliability score
        validation_score = 0.0
        if total_validations > 0:
            validation_score = (passed_validations * 1.0 + warning_validations * 0.5) / total_validations
        
        cross_validation_score = 0.0
        if total_cross_validations > 0:
            cross_validation_score = consistent_cross_validations / total_cross_validations
        
        overall_score = (validation_score * 0.6 + cross_validation_score * 0.4) if (total_validations > 0 or total_cross_validations > 0) else 0.0
        
        # Agent reliability scores
        agent_reliability = {}
        for agent in agents:
            agent_validations = [v for v in validations if v.agent_id == agent.agent_id]
            if agent_validations:
                agent_passed = sum(1 for v in agent_validations if v.status == ValidationStatus.PASSED)
                agent_reliability[agent.name] = agent_passed / len(agent_validations)
            else:
                agent_reliability[agent.name] = 1.0  # No validations = neutral
        
        # Build recommendations
        recommendations = []
        if failed_validations > 0:
            recommendations.append(f"Review {failed_validations} failed validation(s)")
        if inconsistent_cross_validations > 0:
            recommendations.append(f"Investigate {inconsistent_cross_validations} inconsistent cross-validation(s)")
        if overall_score < 0.7:
            recommendations.append("Overall reliability below threshold - consider additional validation")
        
        return ReliabilityReport(
            session_id=session_id,
            total_validations=total_validations,
            passed_validations=passed_validations,
            failed_validations=failed_validations,
            warning_validations=warning_validations,
            total_cross_validations=total_cross_validations,
            consistent_cross_validations=consistent_cross_validations,
            inconsistent_cross_validations=inconsistent_cross_validations,
            overall_reliability_score=overall_score,
            agent_reliability=agent_reliability,
            validation_details=[
                {
                    "checkpoint_id": v.checkpoint_id,
                    "name": v.name,
                    "status": v.status.value,
                    "score": v.score,
                    "agent_id": v.agent_id
                }
                for v in validations
            ],
            cross_validation_details=[
                {
                    "validation_id": v.validation_id,
                    "status": v.status.value,
                    "agreement_score": v.agreement_score,
                    "primary_agent": v.primary_agent_id,
                    "secondary_agent": v.secondary_agent_id
                }
                for v in cross_validations
            ],
            recommendations=recommendations
        )
    
    # ==================== Statistics ====================
    
    def get_stats(self) -> StateStats:
        """Get overall system statistics."""
        sqlite_stats = self.sqlite_store.get_stats()
        
        vector_collections = {}
        for collection in self.vector_store.DEFAULT_COLLECTIONS:
            vector_collections[collection] = self.vector_store.get_collection_stats(collection)
        
        return StateStats(
            total_sessions=sqlite_stats.get("total_sessions", 0),
            active_sessions=sqlite_stats.get("active_sessions", 0),
            total_agents=sqlite_stats.get("total_agents", 0),
            total_tasks=sqlite_stats.get("total_tasks", 0),
            total_tokens=sqlite_stats.get("total_tokens", 0),
            total_cost_usd=sqlite_stats.get("total_cost_usd", 0.0),
            total_validations=sqlite_stats.get("total_validations", 0),
            total_cross_validations=sqlite_stats.get("total_cross_validations", 0),
            vector_collections=vector_collections
        )
    
    # ==================== Cleanup ====================
    
    def delete_session(self, session_id: str) -> None:
        """Delete a session and all associated data."""
        # Delete from vector store
        self.vector_store.delete_by_session(session_id)
        
        # Delete from file store (session directory)
        import shutil
        session_dir = self.file_store._get_session_dir(session_id)
        if session_dir.exists():
            shutil.rmtree(session_dir)
        
        # Note: SQLite uses CASCADE DELETE, so session deletion will cascade
        # But we need to manually delete from sessions table
        with self.sqlite_store._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            conn.commit()
        
        self._audit(session_id, "session", "deleted", {})
    
    def close(self) -> None:
        """Close all stores."""
        self.sqlite_store.close()
        self.vector_store.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Import json for the complete_task method
import json