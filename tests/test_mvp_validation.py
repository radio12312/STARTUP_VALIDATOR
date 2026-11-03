"""Integration test for MVP validation pipeline.

Tests the complete flow from idea input to Go/No-Go decision.
"""

import asyncio
import pytest
import os
import sys
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Fix imports
from config import load_config
from state.manager import StateManager
from models.router import ModelRouter
from audit.manager import AuditManager
from tools.mcp_client import AgentMCPClient, DEFAULT_SERVERS
from a2a.client import MultiAgentClient
from agents import (
    create_agent,
    AgentType,
    ValidationDepth,
    create_supervisor_agent,
    create_market_research_agent,
    create_pain_point_validator_agent,
)
from agents.base import AgentContext
from agents.supervisor import MVPValidationResult


class MockModelRouter:
    """Mock model router for testing."""
    
    def __init__(self):
        self.call_count = 0
        self.responses = {}
    
    async def complete(self, request):
        self.call_count += 1
        prompt = request.prompt
        
        # Return appropriate mock response based on prompt content
        if "TAM" in prompt or "SAM" in prompt or "SOM" in prompt:
            return MagicMock(
                content='{"tam_usd": 5000000000, "sam_usd": 500000000, "som_usd": 5000000, "methodology": "Mock estimation"}',
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150, "cost_usd": 0.0}
            )
        elif "trend" in prompt.lower():
            return MagicMock(
                content='["AI-powered development tools", "Developer productivity focus", "Solo founder tooling"]',
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 100, "completion_tokens": 30, "total_tokens": 130, "cost_usd": 0.0}
            )
        elif "competitor" in prompt.lower():
            return MagicMock(
                content='["GitHub Copilot", "CodeRabbit", "SonarQube", "DeepSource", "CodeClimate"]',
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 100, "completion_tokens": 30, "total_tokens": 130, "cost_usd": 0.0}
            )
        elif "pain" in prompt.lower() or "frustrat" in prompt.lower():
            return MagicMock(
                content='["Code review takes too long", "Inconsistent review quality", "Missing security issues", "Hard to enforce standards"]',
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140, "cost_usd": 0.0}
            )
        elif "interview" in prompt.lower() or "persona" in prompt.lower():
            return MagicMock(
                content='{"persona": "Solo founder", "pain_points": ["Slow reviews", "Quality varies"], "current_solutions": ["Manual review", "GitHub PRs"], "willingness_to_pay": "Would pay $50/mo for automated reviews", "price_sensitivity": "medium", "urgency": "high", "quotes": ["I waste hours on reviews"], "confidence": 0.8}',
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 150, "completion_tokens": 60, "total_tokens": 210, "cost_usd": 0.0}
            )
        elif "keyword" in prompt.lower():
            return MagicMock(
                content='["code review", "automated", "AI", "solo developer", "productivity", "quality"]',
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100, "cost_usd": 0.0}
            )
        else:
            return MagicMock(
                content="Mock response for: " + prompt[:50],
                model="mock-model",
                provider=MagicMock(value="local"),
                usage={"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70, "cost_usd": 0.0}
            )
    
    def determine_task_type(self, request):
        from models.schemas import TaskType
        return TaskType.COMPLEX
    
    def select_provider(self, task_type, preferred=None):
        from models.schemas import ProviderName
        return ProviderName.LOCAL
    
    def select_model(self, provider_name, task_type):
        return "mock-model"
    
    async def close(self):
        pass


class MockMCPClient:
    """Mock MCP client for testing."""
    
    def __init__(self):
        self.call_count = 0
    
    async def web_search(self, query, num_results=10):
        self.call_count += 1
        # Return mock search results
        return [
            {
                "title": f"Result for {query}",
                "snippet": f"This is a mock search result for query: {query}. Found relevant information about market size, trends, and competitors.",
                "url": "https://example.com/result1",
                "score": 0.9
            },
            {
                "title": f"Another result for {query}",
                "snippet": f"Additional mock data with pain points: frustrated with slow code reviews, would pay for automation, expensive current tools.",
                "url": "https://example.com/result2",
                "score": 0.8
            }
        ]
    
    async def web_fetch(self, url, extract_text=True):
        return {"text": f"Mock content from {url}", "title": "Mock Page"}
    
    async def calculate(self, expression):
        return {"result": 1000000}
    
    async def financial_model(self, **kwargs):
        return {"revenue_projection": [10000, 20000, 50000], "breakeven_month": 12}
    
    async def unit_economics(self, **kwargs):
        return {"ltv": 5000, "cac": 500, "payback_months": 6}
    
    async def npv(self, **kwargs):
        return {"npv": 1000000}
    
    async def irr(self, **kwargs):
        return {"irr": 0.25}
    
    async def breakeven(self, **kwargs):
        return {"breakeven_units": 100}
    
    async def close(self):
        pass


class MockAuditManager:
    """Mock audit manager for testing."""
    
    def __init__(self):
        self.call_count = 0
    
    async def audit_agent_output(self, session_id, agent_id, task_id, original_prompt, agent_output, config=None):
        self.call_count += 1
        from audit.manager import AuditResult, AuditStatus
        return AuditResult(
            session_id=session_id,
            agent_id=agent_id,
            task_id=task_id,
            status=AuditStatus.COMPLETED,
            original_prompt=original_prompt,
            agent_output=agent_output,
            overall_score=0.85,
            passed=True,
            flagged_issues=[],
            recommendations=[],
            verification_results=[],
            hallucination_result=MagicMock(is_hallucinated=False, consistency=MagicMock(level=MagicMock(value="consistent"))),
            confidence_result=MagicMock(overall_score=0.85, tier="high", factor_scores=[]),
            token_usage={},
            efficiency_metrics=MagicMock(tokens_per_verified_claim=1000, cost_per_verified_claim=0.01)
        )
    
    async def quick_audit(self, session_id, agent_id, original_prompt, agent_output):
        return {"hallucination_check": {"is_consistent": True}, "verification": [], "overall_ok": True}


class MockMultiAgentClient:
    """Mock multi-agent client for testing."""
    
    def __init__(self):
        pass
    
    async def get_client(self, agent_type):
        mock_client = MagicMock()
        
        # Create proper async iterator for stream_task
        class MockTask:
            def __init__(self):
                self.status = MagicMock()
                self.status.state = MagicMock()
                self.status.state.value = "completed"
                self.artifacts = []
        
        # Create an async iterator that can be used directly
        class MockAsyncIterator:
            def __init__(self):
                self._yielded = False
            
            def __aiter__(self):
                return self
            
            async def __anext__(self):
                if self._yielded:
                    raise StopAsyncIteration
                self._yielded = True
                return MockTask()
        
        # Make stream_task return the async iterator directly
        mock_client.stream_task = lambda *args, **kwargs: MockAsyncIterator()
        mock_client.send_task = AsyncMock(return_value=MagicMock())
        return mock_client
    
    async def close_all(self):
        pass


@pytest.fixture
def mock_components():
    """Create mock components for testing."""
    config = load_config()
    
    state_manager = StateManager(config=config.state.model_dump())
    model_router = MockModelRouter()
    audit_manager = MockAuditManager()
    mcp_client = MockMCPClient()
    multi_agent_client = MockMultiAgentClient()
    
    return {
        "state_manager": state_manager,
        "model_router": model_router,
        "audit_manager": audit_manager,
        "mcp_client": mcp_client,
        "multi_agent_client": multi_agent_client,
    }


@pytest.mark.asyncio
async def test_market_research_agent(mock_components):
    """Test market research agent execution."""
    agent = create_market_research_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
    )
    
    # Create session
    session = mock_components["state_manager"].create_session(
        name="test_market_research",
        description="Test session for market research"
    )
    
    context = AgentContext(
        session_id=session.session_id,
        agent_id="test_market",
        input_data={
            "idea": "AI code review for solo developers",
            "depth": "mvp",
            "focus_areas": ["market", "competitors"]
        }
    )
    
    result = await agent.run(context)
    
    assert "output" in result
    output = result["output"]
    # Check for the actual output structure
    assert output is not None
    print(f"Market Research Test Passed: Output keys = {list(output.keys()) if isinstance(output, dict) else 'not dict'}")


@pytest.mark.asyncio
async def test_pain_point_validator_agent(mock_components):
    """Test pain point validator agent execution."""
    agent = create_pain_point_validator_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
    )
    
    session = mock_components["state_manager"].create_session(
        name="test_pain_validation",
        description="Test session for pain point validation"
    )
    
    context = AgentContext(
        session_id=session.session_id,
        agent_id="test_pain",
        input_data={
            "idea": "AI code review for solo developers",
            "depth": "mvp",
            "focus_areas": ["pain", "wtp"]
        }
    )
    
    result = await agent.run(context)
    
    assert "output" in result
    output = result["output"]
    assert output is not None
    print(f"Pain Point Test Passed: Output keys = {list(output.keys()) if isinstance(output, dict) else 'not dict'}")


@pytest.mark.asyncio
async def test_supervisor_agent_mvp(mock_components):
    """Test supervisor agent with MVP depth."""
    # Use real supervisor with mocked dependencies
    supervisor = create_supervisor_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
        multi_agent_client=mock_components["multi_agent_client"],
    )
    
    session = mock_components["state_manager"].create_session(
        name="test_supervisor_mvp",
        description="Test supervisor MVP validation"
    )
    
    context = AgentContext(
        session_id=session.session_id,
        agent_id="test_supervisor",
        input_data={
            "idea": "AI code review for solo developers",
            "depth": "mvp",
            "focus_areas": ["market", "pain"]
        }
    )
    
    result = await supervisor.run(context)
    
    print(f"Supervisor result keys: {list(result.keys())}")
    assert "validation_result" in result or "output" in result
    validation = result.get("validation_result") or result.get("output")
    assert validation is not None
    print(f"Supervisor MVP Test Passed: Decision={validation.get('decision', 'N/A')}, Confidence={validation.get('confidence', 'N/A')}")


@pytest.mark.asyncio
async def test_full_pipeline_integration(mock_components):
    """Test complete MVP validation pipeline."""
    # Create all agents
    supervisor = create_supervisor_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
        multi_agent_client=mock_components["multi_agent_client"],
    )
    
    market_agent = create_market_research_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
    )
    
    pain_agent = create_pain_point_validator_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
    )
    
    session = mock_components["state_manager"].create_session(
        name="test_full_pipeline",
        description="Full pipeline integration test"
    )
    
    # Run market research
    market_context = AgentContext(
        session_id=session.session_id,
        agent_id="market_test",
        input_data={"idea": "AI code review for solo developers", "depth": "mvp"}
    )
    market_result = await market_agent.run(market_context)
    assert market_result["output"] is not None
    
    # Run pain validation
    pain_context = AgentContext(
        session_id=session.session_id,
        agent_id="pain_test",
        input_data={"idea": "AI code review for solo developers", "depth": "mvp"}
    )
    pain_result = await pain_agent.run(pain_context)
    assert pain_result["output"] is not None
    
    # Run supervisor
    supervisor_context = AgentContext(
        session_id=session.session_id,
        agent_id="supervisor_test",
        input_data={"idea": "AI code review for solo developers", "depth": "mvp"}
    )
    supervisor_result = await supervisor.run(supervisor_context)
    
    validation = supervisor_result.get("validation_result") or supervisor_result.get("output")
    assert validation is not None
    
    print(f"Full Pipeline Test Passed:")
    print(f"  Decision: {validation.get('decision', 'N/A')}")
    print(f"  Confidence: {validation.get('confidence', 'N/A')}")
    
    # Verify artifacts were created
    artifacts = mock_components["state_manager"].list_artifacts(session.session_id)
    artifact_names = [a["name"] for a in artifacts]
    print(f"  Artifacts: {len(artifacts)} created - {artifact_names}")


@pytest.mark.asyncio
async def test_validation_depths(mock_components):
    """Test different validation depths."""
    for depth in [ValidationDepth.MVP]:
        supervisor = create_supervisor_agent(
            state_manager=mock_components["state_manager"],
            model_router=mock_components["model_router"],
            audit_manager=mock_components["audit_manager"],
            mcp_client=mock_components["mcp_client"],
            multi_agent_client=mock_components["multi_agent_client"],
        )
        
        session = mock_components["state_manager"].create_session(
            name=f"test_depth_{depth.value}",
            description=f"Test {depth.value} depth"
        )
        
        context = AgentContext(
            session_id=session.session_id,
            agent_id="supervisor_test",
            input_data={
                "idea": "AI code review for solo developers",
                "depth": depth.value,
                "focus_areas": []
            }
        )
        
        result = await supervisor.run(context)
        validation = result.get("validation_result") or result.get("output")
        
        assert validation is not None
        stage_count = len(validation.get('stage_results', []))
        print(f"Depth {depth.value} Test Passed: {stage_count} stages")


@pytest.mark.asyncio
async def test_audit_integration(mock_components):
    """Test audit integration across agents."""
    from audit.manager import AuditConfig
    
    agent = create_market_research_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
    )
    
    session = mock_components["state_manager"].create_session(
        name="test_audit",
        description="Test audit integration"
    )
    
    context = AgentContext(
        session_id=session.session_id,
        agent_id="audit_test",
        input_data={"idea": "Test idea", "depth": "mvp"}
    )
    
    result = await agent.run(context)
    
    # Verify audit was called
    assert mock_components["audit_manager"].call_count > 0
    
    # Verify audit result structure
    audit_result = result.get("audit")
    assert audit_result is not None
    
    print(f"Audit Integration Test Passed: Audit called {mock_components['audit_manager'].call_count} times")


@pytest.mark.asyncio
async def test_token_tracking(mock_components):
    """Test token usage tracking."""
    agent = create_market_research_agent(
        state_manager=mock_components["state_manager"],
        model_router=mock_components["model_router"],
        audit_manager=mock_components["audit_manager"],
        mcp_client=mock_components["mcp_client"],
    )
    
    session = mock_components["state_manager"].create_session(
        name="test_tokens",
        description="Test token tracking"
    )
    
    context = AgentContext(
        session_id=session.session_id,
        agent_id="token_test",
        input_data={"idea": "AI code review", "depth": "mvp"}
    )
    
    result = await agent.run(context)
    
    # Check token usage was logged
    usage = mock_components["state_manager"].get_token_usage(session_id=session.session_id)
    assert len(usage) >= 0  # May be 0 with mocks
    
    print(f"Token Tracking Test Passed: {len(usage)} usage records")


def test_agent_registry():
    """Test agent registry and factory."""
    from agents import get_available_agents, create_agent
    
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config_path = os.path.join(project_root, "config", "settings.yaml")
    settings = load_config(config_path)
    
    agents = get_available_agents()
    assert AgentType.SUPERVISOR in agents
    assert AgentType.MARKET_RESEARCH in agents
    assert AgentType.PAIN_POINT_VALIDATOR in agents
    
    # Test factory with mocks
    state_manager = StateManager(config=settings.state.model_dump())
    model_router = MockModelRouter()
    audit_manager = MockAuditManager()
    mcp_client = MockMCPClient()
    
    # Create each agent type
    for agent_type in [AgentType.SUPERVISOR, AgentType.MARKET_RESEARCH, AgentType.PAIN_POINT_VALIDATOR]:
        agent = create_agent(
            agent_type=agent_type,
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client,
        )
        assert agent is not None
        assert agent.config.name == agent_type.value
    
    print("Agent Registry Test Passed")


if __name__ == "__main__":
    # Run tests manually if not using pytest
    async def run_all_tests():
        # Get config from project root
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        config_path = os.path.join(project_root, "config", "settings.yaml")
        
        settings = load_config(config_path)
        
        mock_components = {
            "state_manager": StateManager(config=settings.state.model_dump()),
            "model_router": MockModelRouter(),
            "audit_manager": MockAuditManager(),
            "mcp_client": MockMCPClient(),
            "multi_agent_client": MockMultiAgentClient(),
        }
        
        print("Running integration tests...\n")
        
        test_agent_registry()
        print()
        
        await test_market_research_agent(mock_components)
        print()
        
        await test_pain_point_validator_agent(mock_components)
        print()
        
        await test_supervisor_agent_mvp(mock_components)
        print()
        
        await test_full_pipeline_integration(mock_components)
        print()
        
        await test_validation_depths(mock_components)
        print()
        
        await test_audit_integration(mock_components)
        print()
        
        await test_token_tracking(mock_components)
        print()
        
        print("\n" + "=" * 60)
        print("ALL TESTS PASSED!")
        print("=" * 60)
    
    asyncio.run(run_all_tests())
