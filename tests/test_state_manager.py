"""Integration tests for the Hybrid State Manager."""

import os
import shutil
import tempfile
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from state.schemas import (
    SessionStatus, AgentRole, TaskStatus, ValidationStatus, CrossValidationStatus,
    SessionManifest, AgentRecord, TaskRecord, TokenSummary,
    ValidationCheckpoint, CrossValidationRecord, AuditLogEntry, ReliabilityReport
)
from state.file_store import FileStore
from state.sqlite_store import SqliteStore
from state.vector_store import VectorStore
from state.manager import StateManager


# ==================== Fixtures ====================

@pytest.fixture
def temp_workspace():
    """Create a temporary workspace for testing."""
    temp_dir = tempfile.mkdtemp(prefix="state_test_")
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def file_store(temp_workspace):
    """Create a FileStore instance."""
    return FileStore(base_path=temp_workspace, format="markdown")


@pytest.fixture
def sqlite_store(temp_workspace):
    """Create a SqliteStore instance."""
    db_path = os.path.join(temp_workspace, "state.db")
    return SqliteStore(db_path=db_path)


@pytest.fixture
def vector_store(temp_workspace):
    """Create a VectorStore instance."""
    persist_path = os.path.join(temp_workspace, "chroma_db")
    return VectorStore(persist_path=persist_path, embedding_model="all-MiniLM-L6-v2")


@pytest.fixture
def state_manager(temp_workspace):
    """Create a StateManager instance with all stores."""
    config = {
        "file_based": {"base_path": temp_workspace, "format": "markdown"},
        "sqlite": {"path": os.path.join(temp_workspace, "state.db")},
        "vector_db": {
            "path": os.path.join(temp_workspace, "chroma_db"),
            "embedding_model": "all-MiniLM-L6-v2"
        }
    }
    manager = StateManager(config=config)
    yield manager
    manager.close()


# ==================== File Store Tests ====================

class TestFileStore:
    """Tests for FileStore."""
    
    def test_save_and_load_session_manifest(self, file_store):
        """Test saving and loading session manifest."""
        manifest = SessionManifest(
            name="Test Session",
            description="A test session",
            tags=["test", "integration"],
            metadata={"key": "value"}
        )
        
        file_store.save_session_manifest(manifest)
        loaded = file_store.load_session_manifest(manifest.session_id)
        
        assert loaded is not None
        assert loaded.session_id == manifest.session_id
        assert loaded.name == "Test Session"
        assert loaded.description == "A test session"
        assert loaded.tags == ["test", "integration"]
        assert loaded.metadata == {"key": "value"}
        assert loaded.status == SessionStatus.CREATED
    
    def test_list_sessions(self, file_store):
        """Test listing sessions."""
        manifest1 = SessionManifest(name="Session 1")
        manifest2 = SessionManifest(name="Session 2")
        
        file_store.save_session_manifest(manifest1)
        file_store.save_session_manifest(manifest2)
        
        sessions = file_store.list_sessions()
        assert len(sessions) == 2
        # Check both sessions are present (order may vary due to same timestamp)
        names = {s.name for s in sessions}
        assert names == {"Session 1", "Session 2"}
    
    def test_save_and_load_agent_record(self, file_store):
        """Test saving and loading agent record."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        record = AgentRecord(
            session_id=manifest.session_id,
            role=AgentRole.RESEARCHER,
            name="Research Agent",
            model="llama3.1:8b",
            provider="local",
            system_prompt="You are a researcher",
            metadata={"context": "Research context"}
        )
        
        file_store.save_agent_record(record)
        loaded = file_store.load_agent_record(manifest.session_id, record.agent_id)
        
        assert loaded is not None
        assert loaded.agent_id == record.agent_id
        assert loaded.role == AgentRole.RESEARCHER
        assert loaded.name == "Research Agent"
        assert loaded.model == "llama3.1:8b"
        assert loaded.metadata["context"] == "Research context"
    
    def test_save_and_load_task_record(self, file_store):
        """Test saving and loading task record."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        record = TaskRecord(
            session_id=manifest.session_id,
            name="Research Task",
            description="Research competitors",
            task_type="research",
            input_data={"query": "competitors"},
            output_data={"results": ["comp1", "comp2"]},
            tokens_used=100,
            cost_usd=0.001
        )
        
        file_store.save_task_record(record)
        loaded = file_store.load_task_record(manifest.session_id, record.task_id)
        
        assert loaded is not None
        assert loaded.task_id == record.task_id
        assert loaded.name == "Research Task"
        assert loaded.input_data == {"query": "competitors"}
        assert loaded.output_data == {"results": ["comp1", "comp2"]}
        assert loaded.tokens_used == 100
    
    def test_token_usage_jsonl(self, file_store):
        """Test token usage JSONL logging."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        usage1 = TokenSummary(
            session_id=manifest.session_id,
            model="llama3.1:8b",
            provider="local",
            operation="completion",
            prompt_tokens=50,
            completion_tokens=100,
            total_tokens=150,
            cost_usd=0.0001
        )
        
        usage2 = TokenSummary(
            session_id=manifest.session_id,
            model="llama3.1:8b",
            provider="local",
            operation="embedding",
            prompt_tokens=20,
            completion_tokens=0,
            total_tokens=20,
            cost_usd=0.00001
        )
        
        file_store.save_token_usage(usage1)
        file_store.save_token_usage(usage2)
        
        usages = file_store.load_token_usage(manifest.session_id)
        assert len(usages) == 2
        assert usages[0].total_tokens == 150
        assert usages[1].total_tokens == 20
    
    def test_validation_checkpoints(self, file_store):
        """Test validation checkpoint storage."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        checkpoint = ValidationCheckpoint(
            session_id=manifest.session_id,
            name="Fact Check",
            validator="fact_checker",
            criteria={"claims": ["claim1", "claim2"]},
            status=ValidationStatus.PASSED,
            result={"verified": True},
            score=0.95
        )
        
        file_store.save_validation_checkpoint(checkpoint)
        loaded = file_store.load_validation_checkpoint(manifest.session_id, checkpoint.checkpoint_id)
        
        assert loaded is not None
        assert loaded.checkpoint_id == checkpoint.checkpoint_id
        assert loaded.status == ValidationStatus.PASSED
        assert loaded.score == 0.95
    
    def test_cross_validations(self, file_store):
        """Test cross-validation storage."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        validation = CrossValidationRecord(
            session_id=manifest.session_id,
            primary_agent_id="agent1",
            secondary_agent_id="agent2",
            status=CrossValidationStatus.CONSISTENT,
            agreement_score=0.9,
            discrepancies=[],
            primary_result={"answer": "A"},
            secondary_result={"answer": "A"}
        )
        
        file_store.save_cross_validation(validation)
        loaded = file_store.load_cross_validation(manifest.session_id, validation.validation_id)
        
        assert loaded is not None
        assert loaded.validation_id == validation.validation_id
        assert loaded.status == CrossValidationStatus.CONSISTENT
        assert loaded.agreement_score == 0.9
    
    def test_audit_logging(self, file_store):
        """Test audit logging to JSONL."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        entry = AuditLogEntry(
            session_id=manifest.session_id,
            event_type="task",
            action="created",
            details={"task_name": "Test Task"}
        )
        
        file_store.log_audit(entry)
        entries = file_store.load_audit_log(manifest.session_id)
        
        assert len(entries) == 1
        assert entries[0].event_type == "task"
        assert entries[0].action == "created"
        assert entries[0].details["task_name"] == "Test Task"
    
    def test_context_management(self, file_store):
        """Test agent context management."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        record = AgentRecord(
            session_id=manifest.session_id,
            role=AgentRole.RESEARCHER,
            name="Research Agent",
            model="llama3.1:8b",
            provider="local"
        )
        file_store.save_agent_record(record)
        
        context = "This is the research context with findings about competitors."
        file_store.save_context(manifest.session_id, record.agent_id, context, "research")
        
        loaded = file_store.load_context(manifest.session_id, record.agent_id, "research")
        assert loaded is not None
        assert "research context" in loaded
        assert "competitors" in loaded
        
        contexts = file_store.list_contexts(manifest.session_id, record.agent_id)
        assert "research" in contexts
    
    def test_artifacts(self, file_store):
        """Test binary artifact storage."""
        manifest = SessionManifest(name="Test Session")
        file_store.save_session_manifest(manifest)
        
        content = b"Binary artifact content"
        artifact_id = file_store.save_artifact(
            manifest.session_id,
            "test.pdf",
            content,
            metadata={"type": "pdf", "pages": 5}
        )
        
        loaded = file_store.load_artifact(manifest.session_id, artifact_id)
        assert loaded == content
        
        artifacts = file_store.list_artifacts(manifest.session_id)
        assert len(artifacts) == 1
        assert artifacts[0]["name"] == "test.pdf"
        assert artifacts[0]["metadata"]["pages"] == 5


# ==================== SQLite Store Tests ====================

class TestSqliteStore:
    """Tests for SqliteStore."""
    
    def test_save_and_load_session(self, sqlite_store):
        """Test saving and loading session."""
        manifest = SessionManifest(
            name="Test Session",
            description="A test session",
            tags=["test"],
            metadata={"key": "value"}
        )
        
        sqlite_store.save_session(manifest)
        loaded = sqlite_store.load_session(manifest.session_id)
        
        assert loaded is not None
        assert loaded.session_id == manifest.session_id
        assert loaded.name == "Test Session"
        assert loaded.tags == ["test"]
    
    def test_list_sessions_with_filter(self, sqlite_store):
        """Test listing sessions with status filter."""
        manifest1 = SessionManifest(name="Active Session", status=SessionStatus.ACTIVE)
        manifest2 = SessionManifest(name="Completed Session", status=SessionStatus.COMPLETED)
        
        sqlite_store.save_session(manifest1)
        sqlite_store.save_session(manifest2)
        
        active = sqlite_store.list_sessions(status=SessionStatus.ACTIVE)
        assert len(active) == 1
        assert active[0].name == "Active Session"
        
        all_sessions = sqlite_store.list_sessions()
        assert len(all_sessions) == 2
    
    def test_update_session_stats(self, sqlite_store):
        """Test updating session statistics."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        sqlite_store.update_session_stats(
            manifest.session_id,
            agent_count=3,
            task_count=5,
            total_tokens=1000,
            total_cost_usd=0.01
        )
        
        loaded = sqlite_store.load_session(manifest.session_id)
        assert loaded.agent_count == 3
        assert loaded.task_count == 5
        assert loaded.total_tokens == 1000
        assert loaded.total_cost_usd == 0.01
    
    def test_agent_crud(self, sqlite_store):
        """Test agent CRUD operations."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        record = AgentRecord(
            session_id=manifest.session_id,
            role=AgentRole.ANALYST,
            name="Analyst Agent",
            model="gpt-4",
            provider="openai"
        )
        
        sqlite_store.save_agent(record)
        loaded = sqlite_store.load_agent(record.agent_id)
        
        assert loaded is not None
        assert loaded.role == AgentRole.ANALYST
        assert loaded.name == "Analyst Agent"
    
    def test_task_crud(self, sqlite_store):
        """Test task CRUD operations."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        agent = AgentRecord(
            session_id=manifest.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        sqlite_store.save_agent(agent)
        
        task = TaskRecord(
            session_id=manifest.session_id,
            agent_id=agent.agent_id,
            name="Analysis Task",
            task_type="analysis",
            status=TaskStatus.PENDING
        )
        
        sqlite_store.save_task(task)
        loaded = sqlite_store.load_task(task.task_id)
        
        assert loaded is not None
        assert loaded.name == "Analysis Task"
        assert loaded.agent_id == agent.agent_id
    
    def test_list_tasks_with_filters(self, sqlite_store):
        """Test listing tasks with filters."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        agent = AgentRecord(
            session_id=manifest.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        sqlite_store.save_agent(agent)
        
        task1 = TaskRecord(session_id=manifest.session_id, agent_id=agent.agent_id, name="Task 1", status=TaskStatus.PENDING)
        task2 = TaskRecord(session_id=manifest.session_id, agent_id=agent.agent_id, name="Task 2", status=TaskStatus.COMPLETED)
        task3 = TaskRecord(session_id=manifest.session_id, agent_id=agent.agent_id, name="Task 3", status=TaskStatus.PENDING)
        
        sqlite_store.save_task(task1)
        sqlite_store.save_task(task2)
        sqlite_store.save_task(task3)
        
        pending = sqlite_store.list_tasks(manifest.session_id, status=TaskStatus.PENDING)
        assert len(pending) == 2
        
        completed = sqlite_store.list_tasks(manifest.session_id, status=TaskStatus.COMPLETED)
        assert len(completed) == 1
    
    def test_token_usage_queries(self, sqlite_store):
        """Test token usage queries and aggregation."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        agent = AgentRecord(
            session_id=manifest.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        sqlite_store.save_agent(agent)
        
        # Log multiple token usages
        usages = [
            TokenSummary(session_id=manifest.session_id, agent_id=agent.agent_id, model="llama3.1:8b", provider="local", operation="completion", prompt_tokens=100, completion_tokens=200, total_tokens=300, cost_usd=0.001),
            TokenSummary(session_id=manifest.session_id, agent_id=agent.agent_id, model="llama3.1:8b", provider="local", operation="completion", prompt_tokens=50, completion_tokens=100, total_tokens=150, cost_usd=0.0005),
            TokenSummary(session_id=manifest.session_id, agent_id=agent.agent_id, model="gpt-4", provider="openai", operation="embedding", prompt_tokens=20, completion_tokens=0, total_tokens=20, cost_usd=0.0001),
        ]
        
        for usage in usages:
            sqlite_store.save_token_usage(usage)
        
        # Query by session
        session_usages = sqlite_store.get_token_usage(session_id=manifest.session_id)
        assert len(session_usages) == 3
        
        # Query by model
        llama_usages = sqlite_store.get_token_usage(session_id=manifest.session_id, model="llama3.1:8b")
        assert len(llama_usages) == 2
        
        # Aggregation
        agg = sqlite_store.get_token_aggregation(manifest.session_id, group_by="model")
        assert len(agg) == 2
        llama_agg = next(a for a in agg if a["model"] == "llama3.1:8b")
        assert llama_agg["total_tokens"] == 450
    
    def test_validation_checkpoints(self, sqlite_store):
        """Test validation checkpoint storage."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        checkpoint = ValidationCheckpoint(
            session_id=manifest.session_id,
            name="Hallucination Check",
            validator="hallucination_detector",
            criteria={"threshold": 0.8},
            status=ValidationStatus.PASSED,
            result={"score": 0.9, "hallucinations": []},
            score=0.9
        )
        
        sqlite_store.save_validation(checkpoint)
        loaded = sqlite_store.load_validation(checkpoint.checkpoint_id)
        
        assert loaded is not None
        assert loaded.name == "Hallucination Check"
        assert loaded.status == ValidationStatus.PASSED
        assert loaded.score == 0.9
    
    def test_cross_validations(self, sqlite_store):
        """Test cross-validation storage."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        agent1 = AgentRecord(session_id=manifest.session_id, role=AgentRole.RESEARCHER, name="Agent 1", model="llama3.1:8b", provider="local")
        agent2 = AgentRecord(session_id=manifest.session_id, role=AgentRole.VALIDATOR, name="Agent 2", model="gpt-4", provider="openai")
        sqlite_store.save_agent(agent1)
        sqlite_store.save_agent(agent2)
        
        validation = CrossValidationRecord(
            session_id=manifest.session_id,
            primary_agent_id=agent1.agent_id,
            secondary_agent_id=agent2.agent_id,
            status=CrossValidationStatus.CONSISTENT,
            agreement_score=0.95,
            primary_result={"answer": "A"},
            secondary_result={"answer": "A"}
        )
        
        sqlite_store.save_cross_validation(validation)
        loaded = sqlite_store.load_cross_validation(validation.validation_id)
        
        assert loaded is not None
        assert loaded.agreement_score == 0.95
        assert loaded.status == CrossValidationStatus.CONSISTENT
    
    def test_audit_logs_query(self, sqlite_store):
        """Test audit log querying."""
        manifest = SessionManifest(name="Test Session")
        sqlite_store.save_session(manifest)
        
        entries = [
            AuditLogEntry(session_id=manifest.session_id, event_type="task", action="created", details={"name": "Task 1"}),
            AuditLogEntry(session_id=manifest.session_id, event_type="task", action="completed", details={"name": "Task 1"}),
            AuditLogEntry(session_id=manifest.session_id, event_type="agent", action="started", details={"agent": "Agent 1"}),
        ]
        
        for entry in entries:
            sqlite_store.log_audit(entry)
        
        # Query by session
        logs = sqlite_store.query_audit_logs(session_id=manifest.session_id)
        assert len(logs) == 3
        
        # Query by event type
        task_logs = sqlite_store.query_audit_logs(session_id=manifest.session_id, event_type="task")
        assert len(task_logs) == 2
    
    def test_get_stats(self, sqlite_store):
        """Test getting database statistics."""
        manifest = SessionManifest(name="Test Session", status=SessionStatus.ACTIVE)
        sqlite_store.save_session(manifest)
        
        agent = AgentRecord(session_id=manifest.session_id, role=AgentRole.RESEARCHER, name="Agent", model="llama3.1:8b", provider="local")
        sqlite_store.save_agent(agent)
        
        task = TaskRecord(session_id=manifest.session_id, agent_id=agent.agent_id, name="Task", status=TaskStatus.PENDING)
        sqlite_store.save_task(task)
        
        sqlite_store.save_token_usage(TokenSummary(session_id=manifest.session_id, agent_id=agent.agent_id, model="llama3.1:8b", provider="local", operation="completion", total_tokens=100, cost_usd=0.001))
        
        stats = sqlite_store.get_stats()
        assert stats["total_sessions"] == 1
        assert stats["active_sessions"] == 1
        assert stats["total_agents"] == 1
        assert stats["total_tasks"] == 1
        assert stats["total_tokens"] == 100


# ==================== Vector Store Tests ====================

class TestVectorStore:
    """Tests for VectorStore."""
    
    def test_add_and_search_document(self, vector_store):
        """Test adding and searching documents."""
        doc_id = vector_store.add_document(
            collection=vector_store.RESEARCH_FINDINGS,
            content="Apple Inc. reported record revenue of $394.3 billion in 2023.",
            metadata={"source": "earnings_report", "company": "Apple"},
            session_id="session1",
            agent_id="agent1"
        )
        
        assert doc_id is not None
        
        results = vector_store.search(
            collection=vector_store.RESEARCH_FINDINGS,
            query="Apple revenue 2023",
            n_results=5
        )
        
        assert len(results) == 1
        assert results[0].id == doc_id
        assert "Apple" in results[0].content
        assert results[0].score > 0.5
    
    def test_batch_add_documents(self, vector_store):
        """Test batch adding documents."""
        documents = [
            {"content": "Microsoft Azure revenue grew 30% year over year.", "metadata": {"source": "earnings", "company": "Microsoft"}},
            {"content": "Google Cloud revenue reached $33 billion in 2023.", "metadata": {"source": "earnings", "company": "Google"}},
            {"content": "AWS remains the market leader with $90 billion revenue.", "metadata": {"source": "earnings", "company": "Amazon"}},
        ]
        
        ids = vector_store.add_documents_batch(
            collection=vector_store.RESEARCH_FINDINGS,
            documents=documents
        )
        
        assert len(ids) == 3
        
        results = vector_store.search(
            collection=vector_store.RESEARCH_FINDINGS,
            query="cloud revenue",
            n_results=10
        )
        
        assert len(results) == 3
    
    def test_search_with_filter(self, vector_store):
        """Test searching with metadata filter."""
        vector_store.add_document(
            collection=vector_store.RESEARCH_FINDINGS,
            content="Apple iPhone sales increased.",
            metadata={"company": "Apple", "product": "iPhone"},
            session_id="session1"
        )
        
        vector_store.add_document(
            collection=vector_store.RESEARCH_FINDINGS,
            content="Microsoft Surface sales decreased.",
            metadata={"company": "Microsoft", "product": "Surface"},
            session_id="session1"
        )
        
        # Filter by company
        results = vector_store.search(
            collection=vector_store.RESEARCH_FINDINGS,
            query="sales",
            n_results=10,
            filter_metadata={"company": "Apple"}
        )
        
        assert len(results) == 1
        assert results[0].metadata["company"] == "Apple"
    
    def test_cross_collection_search(self, vector_store):
        """Test searching across multiple collections."""
        vector_store.add_document(
            collection=vector_store.RESEARCH_FINDINGS,
            content="AI market growing rapidly.",
            metadata={"topic": "AI"}
        )
        
        vector_store.add_document(
            collection=vector_store.AGENT_MEMORIES,
            content="Remember to check AI trends.",
            metadata={"memory_type": "reminder"}
        )
        
        results = vector_store.search_across_collections(
            query="AI market",
            collections=[vector_store.RESEARCH_FINDINGS, vector_store.AGENT_MEMORIES],
            n_results_per_collection=5
        )
        
        assert vector_store.RESEARCH_FINDINGS in results
        assert vector_store.AGENT_MEMORIES in results
        assert len(results[vector_store.RESEARCH_FINDINGS]) == 1
    
    def test_specialized_methods(self, vector_store):
        """Test specialized methods for agent system."""
        # Research finding
        finding_id = vector_store.save_research_finding(
            session_id="session1",
            agent_id="agent1",
            finding="Competitor X launched new AI product.",
            source="news_article",
            topic="competitor_analysis",
            confidence=0.9
        )
        
        results = vector_store.search(
            collection=vector_store.RESEARCH_FINDINGS,
            query="competitor AI product",
            n_results=5
        )
        assert len(results) == 1
        assert results[0].metadata["topic"] == "competitor_analysis"
        
        # Agent memory
        memory_id = vector_store.save_agent_memory(
            session_id="session1",
            agent_id="agent1",
            memory="User prefers detailed analysis over summaries.",
            memory_type="preference",
            importance=0.8
        )
        
        memories = vector_store.search(
            collection=vector_store.AGENT_MEMORIES,
            query="user preference",
            n_results=5
        )
        assert len(memories) == 1
        assert memories[0].metadata["memory_type"] == "preference"
    
    def test_web_search_cache(self, vector_store):
        """Test web search caching."""
        results = [
            {"url": "https://example.com/1", "title": "Result 1", "snippet": "Content 1"},
            {"url": "https://example.com/2", "title": "Result 2", "snippet": "Content 2"},
        ]
        
        cache_id = vector_store.save_web_search_result(
            query="best AI models 2024",
            results=results,
            session_id="session1"
        )
        
        # Verify the cache was saved by direct document retrieval
        doc = vector_store.get_document(vector_store.WEB_SEARCH_CACHE, cache_id)
        assert doc is not None
        cached = json.loads(doc.content)
        assert cached["results"] == results
        assert cached["query"] == "best AI models 2024"
    
    def test_financial_data(self, vector_store):
        """Test financial data storage."""
        data = {"revenue": 1000000, "profit": 200000, "quarter": "Q4 2023"}
        
        doc_id = vector_store.save_financial_data(
            session_id="session1",
            agent_id="agent1",
            data=data,
            data_type="quarterly_report",
            source="sec_filing"
        )
        
        results = vector_store.search(
            collection=vector_store.FINANCIAL_DATA,
            query="quarterly revenue profit",
            n_results=5
        )
        
        assert len(results) == 1
        assert "revenue" in results[0].content
    
    def test_deduplication(self, vector_store):
        """Test add_if_unique for deduplication."""
        content = "This is a unique research finding about market trends."
        
        # First add
        doc_id1, is_new1 = vector_store.add_if_unique(
            collection=vector_store.RESEARCH_FINDINGS,
            content=content,
            similarity_threshold=0.9
        )
        assert is_new1 is True
        
        # Try to add similar content
        doc_id2, is_new2 = vector_store.add_if_unique(
            collection=vector_store.RESEARCH_FINDINGS,
            content="This is a unique research finding about market trends.",  # Exact duplicate
            similarity_threshold=0.9
        )
        assert is_new2 is False
        assert doc_id2 == doc_id1
        
        # Add different content
        doc_id3, is_new3 = vector_store.add_if_unique(
            collection=vector_store.RESEARCH_FINDINGS,
            content="Completely different content about something else.",
            similarity_threshold=0.9
        )
        assert is_new3 is True
        assert doc_id3 != doc_id1
    
    def test_collection_stats(self, vector_store):
        """Test collection statistics."""
        vector_store.add_document(
            collection=vector_store.RESEARCH_FINDINGS,
            content="Test content for statistics.",
            metadata={}
        )
        
        stats = vector_store.get_collection_stats(vector_store.RESEARCH_FINDINGS)
        assert stats.collection_name == vector_store.RESEARCH_FINDINGS
        assert stats.document_count == 1
        assert stats.total_characters > 0


# ==================== State Manager Integration Tests ====================

class TestStateManagerIntegration:
    """Integration tests for StateManager combining all stores."""
    
    def test_full_session_lifecycle(self, state_manager):
        """Test complete session lifecycle: create -> save context -> search -> log tokens -> log hallucination checks -> get reliability report."""
        # 1. Create session
        session = state_manager.create_session(
            name="Market Research Session",
            description="Research AI market competitors",
            tags=["market_research", "AI"]
        )
        
        assert session.name == "Market Research Session"
        assert session.status == SessionStatus.CREATED
        
        # 2. Create agents
        researcher = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.RESEARCHER,
            name="Market Researcher",
            model="llama3.1:8b",
            provider="local",
            system_prompt="You are a market researcher."
        )
        
        analyst = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.ANALYST,
            name="Data Analyst",
            model="gpt-4",
            provider="openai",
            system_prompt="You are a data analyst."
        )
        
        # 3. Create tasks
        task1 = state_manager.create_task(
            session_id=session.session_id,
            agent_id=researcher.agent_id,
            name="Competitor Analysis",
            description="Analyze top 5 AI competitors",
            task_type="research",
            input_data={"competitors": ["OpenAI", "Anthropic", "Google", "Meta", "Microsoft"]}
        )
        
        task2 = state_manager.create_task(
            session_id=session.session_id,
            agent_id=analyst.agent_id,
            name="Financial Analysis",
            description="Analyze financial metrics",
            task_type="analysis"
        )
        
        # 4. Start and complete tasks
        state_manager.start_task(session.session_id, task1.task_id)
        state_manager.complete_task(
            session_id=session.session_id,
            task_id=task1.task_id,
            output_data={"findings": ["OpenAI leads in LLMs", "Anthropic focuses on safety", "Google has massive data"]},
            tokens_used=500,
            cost_usd=0.005
        )
        
        state_manager.start_task(session.session_id, task2.task_id)
        state_manager.complete_task(
            session_id=session.session_id,
            task_id=task2.task_id,
            output_data={"revenue_comparison": {"OpenAI": 2000000000, "Anthropic": 500000000}},
            tokens_used=300,
            cost_usd=0.01
        )
        
        # 5. Save context from agents
        state_manager.save_context(
            session_id=session.session_id,
            agent_id=researcher.agent_id,
            context="Found that OpenAI has 40% market share in LLMs. Anthropic differentiates with Constitutional AI.",
            context_type="research_findings"
        )
        
        state_manager.save_context(
            session_id=session.session_id,
            agent_id=analyst.agent_id,
            context="Financial analysis shows OpenAI revenue growing 100% YoY. Anthropic revenue growing 200% YoY but from smaller base.",
            context_type="financial_analysis"
        )
        
        # 6. Save research findings to vector store
        state_manager.save_research_finding(
            session_id=session.session_id,
            agent_id=researcher.agent_id,
            finding="OpenAI dominates enterprise LLM market with 40% share",
            source="industry_report_2024",
            topic="market_share",
            confidence=0.95
        )
        
        state_manager.save_research_finding(
            session_id=session.session_id,
            agent_id=researcher.agent_id,
            finding="Anthropic's Constitutional AI approach attracts safety-conscious enterprises",
            source="analyst_briefing",
            topic="differentiation",
            confidence=0.85
        )
        
        # 7. Log token usage
        state_manager.log_token_usage(
            model="llama3.1:8b",
            provider="local",
            operation="research",
            prompt_tokens=1000,
            completion_tokens=2000,
            total_tokens=3000,
            cost_usd=0.0,
            session_id=session.session_id,
            agent_id=researcher.agent_id
        )
        
        state_manager.log_token_usage(
            model="gpt-4",
            provider="openai",
            operation="analysis",
            prompt_tokens=500,
            completion_tokens=1000,
            total_tokens=1500,
            cost_usd=0.045,
            session_id=session.session_id,
            agent_id=analyst.agent_id
        )
        
        # 8. Create validation checkpoints
        validation1 = state_manager.create_validation(
            session_id=session.session_id,
            agent_id=researcher.agent_id,
            task_id=task1.task_id,
            name="Fact Check - Market Share",
            validator="fact_checker_v1",
            criteria={"claim": "OpenAI 40% market share", "sources_required": 2}
        )
        
        state_manager.update_validation(
            checkpoint=validation1,
            status=ValidationStatus.PASSED,
            result={"verified": True, "sources": ["Gartner 2024", "IDC 2024"]},
            score=0.95
        )
        
        validation2 = state_manager.create_validation(
            session_id=session.session_id,
            agent_id=analyst.agent_id,
            task_id=task2.task_id,
            name="Financial Data Accuracy",
            validator="financial_validator",
            criteria={"data_source": "SEC filings", "accuracy_threshold": 0.95}
        )
        
        state_manager.update_validation(
            checkpoint=validation2,
            status=ValidationStatus.PASSED,
            result={"accuracy": 0.98, "discrepancies": []},
            score=0.98
        )
        
        # 9. Cross-validation between agents
        cross_val = state_manager.create_cross_validation(
            session_id=session.session_id,
            primary_agent_id=researcher.agent_id,
            secondary_agent_id=analyst.agent_id,
            task_id=task1.task_id
        )
        
        state_manager.update_cross_validation(
            validation=cross_val,
            status=CrossValidationStatus.CONSISTENT,
            agreement_score=0.92,
            discrepancies=[],
            primary_result={"market_leader": "OpenAI", "share": "40%"},
            secondary_result={"market_leader": "OpenAI", "share": "38-42%"}
        )
        
        # 10. Search knowledge
        search_results = state_manager.search_session_knowledge(
            query="OpenAI market share",
            session_id=session.session_id,
            n_results=5
        )
        
        assert len(search_results) > 0
        assert any("OpenAI" in r.content for r in search_results)
        
        # 11. Get token aggregation
        token_agg = state_manager.get_token_aggregation(session.session_id, group_by="model")
        assert len(token_agg) == 2
        
        # 12. Generate reliability report
        report = state_manager.generate_reliability_report(session.session_id)
        
        assert report.session_id == session.session_id
        assert report.total_validations == 2
        assert report.passed_validations == 2
        assert report.total_cross_validations == 1
        assert report.consistent_cross_validations == 1
        assert report.overall_reliability_score > 0.9
        assert len(report.agent_reliability) == 2
        
        # 13. Complete session
        state_manager.complete_session(session.session_id)
        completed = state_manager.get_session(session.session_id)
        assert completed.status == SessionStatus.COMPLETED
    
    def test_cross_session_knowledge_search(self, state_manager):
        """Test searching across multiple sessions for shared knowledge."""
        # Create first session
        session1 = state_manager.create_session(name="Session 1: Q1 Research")
        researcher1 = state_manager.create_agent(
            session_id=session1.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        
        state_manager.save_research_finding(
            session_id=session1.session_id,
            agent_id=researcher1.agent_id,
            finding="Competitor A launched new AI chip in Q1",
            source="press_release",
            topic="hardware",
            confidence=0.9
        )
        
        state_manager.save_research_finding(
            session_id=session1.session_id,
            agent_id=researcher1.agent_id,
            finding="Competitor B acquired startup for $500M",
            source="news",
            topic="acquisitions",
            confidence=0.85
        )
        
        # Create second session
        session2 = state_manager.create_session(name="Session 2: Q2 Research")
        researcher2 = state_manager.create_agent(
            session_id=session2.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        
        state_manager.save_research_finding(
            session_id=session2.session_id,
            agent_id=researcher2.agent_id,
            finding="Competitor A's AI chip shows 2x performance improvement",
            source="benchmark",
            topic="hardware",
            confidence=0.95
        )
        
        state_manager.save_research_finding(
            session_id=session2.session_id,
            agent_id=researcher2.agent_id,
            finding="Competitor C enters market with new LLM",
            source="announcement",
            topic="new_entrants",
            confidence=0.8
        )
        
        # Cross-session search for Competitor A
        results = state_manager.search_cross_session(
            query="Competitor A AI chip",
            n_results=10
        )
        
        assert len(results) >= 2
        # Should find results from both sessions
        sessions_found = set(r.session_id for r in results)
        assert session1.session_id in sessions_found
        assert session2.session_id in sessions_found
        
        # Search for shared topic
        hardware_results = state_manager.search_cross_session(
            query="hardware AI chip",
            n_results=10
        )
        
        assert len(hardware_results) >= 2
    
    def test_token_usage_aggregation(self, state_manager):
        """Test token usage aggregation by model/agent/operation."""
        session = state_manager.create_session(name="Token Test Session")
        
        agent1 = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.RESEARCHER,
            name="Agent 1",
            model="llama3.1:8b",
            provider="local"
        )
        
        agent2 = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.ANALYST,
            name="Agent 2",
            model="gpt-4",
            provider="openai"
        )
        
        # Log various token usages
        usages = [
            (session.session_id, agent1.agent_id, "llama3.1:8b", "local", "research", 1000, 2000, 3000, 0.0),
            (session.session_id, agent1.agent_id, "llama3.1:8b", "local", "analysis", 500, 1000, 1500, 0.0),
            (session.session_id, agent2.agent_id, "gpt-4", "openai", "research", 200, 500, 700, 0.021),
            (session.session_id, agent2.agent_id, "gpt-4", "openai", "analysis", 300, 800, 1100, 0.033),
            (session.session_id, agent2.agent_id, "gpt-4", "openai", "embedding", 100, 0, 100, 0.0001),
        ]
        
        for s_id, a_id, model, provider, op, pt, ct, tt, cost in usages:
            state_manager.log_token_usage(
                session_id=s_id,
                agent_id=a_id,
                model=model,
                provider=provider,
                operation=op,
                prompt_tokens=pt,
                completion_tokens=ct,
                total_tokens=tt,
                cost_usd=cost
            )
        
        # Aggregate by model
        by_model = state_manager.get_token_aggregation(session.session_id, group_by="model")
        assert len(by_model) == 2
        
        llama_agg = next(m for m in by_model if m["model"] == "llama3.1:8b")
        assert llama_agg["total_tokens"] == 4500
        assert llama_agg["total_cost"] == 0.0
        
        gpt4_agg = next(m for m in by_model if m["model"] == "gpt-4")
        assert gpt4_agg["total_tokens"] == 1900
        assert abs(gpt4_agg["total_cost"] - 0.0541) < 0.0001
        
        # Aggregate by operation
        by_op = state_manager.get_token_aggregation(session.session_id, group_by="operation")
        assert len(by_op) == 3
        
        research_agg = next(o for o in by_op if o["operation"] == "research")
        assert research_agg["total_tokens"] == 3700
        
        # Aggregate by agent
        by_agent = state_manager.get_token_aggregation(session.session_id, group_by="agent_id")
        assert len(by_agent) == 2
    
    def test_validation_checkpoint_tracking(self, state_manager):
        """Test validation checkpoint tracking with cross-validation."""
        session = state_manager.create_session(name="Validation Test Session")
        
        agent1 = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        
        agent2 = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.VALIDATOR,
            name="Validator",
            model="gpt-4",
            provider="openai"
        )
        
        task = state_manager.create_task(
            session_id=session.session_id,
            agent_id=agent1.agent_id,
            name="Research Task",
            task_type="research"
        )
        
        # Create multiple validation checkpoints
        validations = [
            ("Fact Check 1", ValidationStatus.PASSED, 0.95),
            ("Fact Check 2", ValidationStatus.PASSED, 0.90),
            ("Fact Check 3", ValidationStatus.WARNING, 0.70),
            ("Fact Check 4", ValidationStatus.FAILED, 0.30),
        ]
        
        for name, status, score in validations:
            val = state_manager.create_validation(
                session_id=session.session_id,
                agent_id=agent1.agent_id,
                task_id=task.task_id,
                name=name,
                validator="automated_fact_checker",
                criteria={"threshold": 0.8}
            )
            state_manager.update_validation(val, status, {"score": score}, score)
        
        # Cross-validations
        cross_val1 = state_manager.create_cross_validation(
            session_id=session.session_id,
            primary_agent_id=agent1.agent_id,
            secondary_agent_id=agent2.agent_id,
            task_id=task.task_id
        )
        state_manager.update_cross_validation(
            cross_val1, CrossValidationStatus.CONSISTENT, 0.9, [], {}, {}
        )
        
        cross_val2 = state_manager.create_cross_validation(
            session_id=session.session_id,
            primary_agent_id=agent1.agent_id,
            secondary_agent_id=agent2.agent_id,
            task_id=task.task_id
        )
        state_manager.update_cross_validation(
            cross_val2, CrossValidationStatus.INCONSISTENT, 0.4, [{"issue": "date mismatch"}], {}, {}
        )
        
        # Generate report
        report = state_manager.generate_reliability_report(session.session_id)
        
        assert report.total_validations == 4
        assert report.passed_validations == 2
        assert report.warning_validations == 1
        assert report.failed_validations == 1
        assert report.total_cross_validations == 2
        assert report.consistent_cross_validations == 1
        assert report.inconsistent_cross_validations == 1
        assert report.overall_reliability_score < 0.8  # Due to failed validation and inconsistent cross-val
        
        # Check recommendations
        assert any("failed validation" in r.lower() for r in report.recommendations)
        assert any("inconsistent cross-validation" in r.lower() for r in report.recommendations)
    
    def test_audit_trail_immutability(self, state_manager):
        """Test that audit trail is immutable and queryable."""
        session = state_manager.create_session(name="Audit Test Session")
        
        agent = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        
        # Perform actions that generate audit logs
        task = state_manager.create_task(
            session_id=session.session_id,
            agent_id=agent.agent_id,
            name="Test Task",
            task_type="test"
        )
        
        state_manager.start_task(session.session_id, task.task_id)
        state_manager.complete_task(
            session_id=session.session_id,
            task_id=task.task_id,
            output_data={"result": "success"},
            tokens_used=100,
            cost_usd=0.001
        )
        
        # Query audit logs from SQLite (queryable)
        sqlite_logs = state_manager.get_audit_log(session_id=session.session_id)
        assert len(sqlite_logs) >= 3  # session created, agent created, task created, task started, task completed
        
        # Get immutable trail from file store
        file_logs = state_manager.get_audit_trail(session.session_id)
        assert len(file_logs) >= 3
        
        # Both should have same events
        sqlite_actions = {(log.event_type, log.action) for log in sqlite_logs}
        file_actions = {(log.event_type, log.action) for log in file_logs}
        
        # File store should have at least all SQLite events (may have more from vector store ops)
        assert sqlite_actions.issubset(file_actions) or file_actions.issubset(sqlite_actions)
    
    def test_session_context_persistence(self, state_manager):
        """Test session context saving and retrieval."""
        session = state_manager.create_session(name="Context Test Session")
        
        agent = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        
        # Save context to file store (human-readable)
        context = "Key finding: Market size is $50B and growing at 25% CAGR."
        state_manager.save_context(session.session_id, agent.agent_id, context, "market_analysis")
        
        # Retrieve from file store
        loaded = state_manager.load_context(session.session_id, agent.agent_id, "market_analysis")
        assert loaded is not None
        assert "Market size" in loaded
        assert "$50B" in loaded
        
        # Save session-level context to vector store
        state_manager.save_session_context(
            session_id=session.session_id,
            context="Session summary: Researched AI market, found $50B market size with 25% CAGR. Key competitors: OpenAI, Anthropic, Google.",
            context_type="summary"
        )
        
        # Search for session context
        results = state_manager.search_session_knowledge(
            query="market size CAGR",
            session_id=session.session_id
        )
        
        assert len(results) > 0
        assert any("$50B" in r.content or "25%" in r.content for r in results)
    
    def test_get_stats(self, state_manager):
        """Test getting overall system statistics."""
        # Create some data
        session1 = state_manager.create_session(name="Session 1")
        # Set session1 to active
        state_manager.update_session(SessionManifest(
            session_id=session1.session_id,
            name="Session 1",
            status=SessionStatus.ACTIVE,
            created_at=session1.created_at,
            updated_at=session1.updated_at
        ))
        session2 = state_manager.create_session(name="Session 2")
        state_manager.complete_session(session2.session_id)
        
        agent1 = state_manager.create_agent(
            session_id=session1.session_id,
            role=AgentRole.RESEARCHER,
            name="Agent 1",
            model="llama3.1:8b",
            provider="local"
        )
        
        state_manager.create_task(
            session_id=session1.session_id,
            agent_id=agent1.agent_id,
            name="Task 1",
            task_type="research"
        )
        
        state_manager.log_token_usage(
            session_id=session1.session_id,
            agent_id=agent1.agent_id,
            model="llama3.1:8b",
            provider="local",
            operation="test",
            prompt_tokens=100,
            completion_tokens=200,
            total_tokens=300,
            cost_usd=0.0
        )
        
        state_manager.create_validation(
            session_id=session1.session_id,
            agent_id=agent1.agent_id,
            name="Test Validation",
            validator="test",
            criteria={}
        )
        
        state_manager.create_cross_validation(
            session_id=session1.session_id,
            primary_agent_id=agent1.agent_id,
            secondary_agent_id=agent1.agent_id  # Same agent for test
        )
        
        stats = state_manager.get_stats()
        
        assert stats.total_sessions == 2
        assert stats.active_sessions == 1  # session1 is active, session2 completed
        assert stats.total_agents == 1
        assert stats.total_tasks == 1
        assert stats.total_tokens == 300
        assert stats.total_validations == 1
        assert stats.total_cross_validations == 1
        assert len(stats.vector_collections) > 0
    
    def test_delete_session(self, state_manager):
        """Test deleting a session and all associated data."""
        session = state_manager.create_session(name="Delete Test Session")
        
        agent = state_manager.create_agent(
            session_id=session.session_id,
            role=AgentRole.RESEARCHER,
            name="Researcher",
            model="llama3.1:8b",
            provider="local"
        )
        
        state_manager.create_task(
            session_id=session.session_id,
            agent_id=agent.agent_id,
            name="Task",
            task_type="test"
        )
        
        state_manager.save_research_finding(
            session_id=session.session_id,
            agent_id=agent.agent_id,
            finding="Test finding",
            source="test",
            topic="test"
        )
        
        # Verify data exists
        assert state_manager.get_session(session.session_id) is not None
        assert len(state_manager.list_agents(session.session_id)) == 1
        
        # Delete session
        state_manager.delete_session(session.session_id)
        
        # Verify data is gone
        assert state_manager.get_session(session.session_id) is None
        
        # Vector store should have no documents for this session
        results = state_manager.search_session_knowledge(
            query="test finding",
            session_id=session.session_id
        )
        assert len(results) == 0


# ==================== Run Tests ====================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])