"""Agent Registry - Central registry for all agent types.

Provides factory functions to create configured agent instances.
"""

from typing import Dict, Any, Optional, List
from enum import Enum

from agents.base import BaseAgent, AgentConfig, AgentContext
from agents.supervisor import SupervisorAgent, ValidationDepth, create_supervisor_agent
from agents.research.market_research import MarketResearchAgent, create_market_research_agent
from agents.research.pain_point_validator import PainPointValidatorAgent, create_pain_point_validator_agent
from agents.research.solution_fit_analyzer import SolutionFitAnalyzerAgent, create_solution_fit_analyzer_agent
from agents.research.business_model_validator import BusinessModelValidatorAgent, create_business_model_validator_agent
from agents.research.gtm_strategist import GTMStrategistAgent, create_gtm_strategist_agent
from agents.research.report_generator import ReportGeneratorAgent, create_report_generator_agent
from state.manager import StateManager
from models.router import ModelRouter
from audit.manager import AuditManager
from tools.mcp_client import AgentMCPClient
from a2a.client import MultiAgentClient
from state.schemas import AgentRole


class AgentType(str, Enum):
    """Registered agent types."""
    SUPERVISOR = "supervisor"
    MARKET_RESEARCH = "market_research"
    PAIN_POINT_VALIDATOR = "pain_point_validator"
    SOLUTION_FIT_ANALYZER = "solution_fit_analyzer"
    BUSINESS_MODEL_VALIDATOR = "business_model_validator"
    GTM_STRATEGIST = "gtm_strategist"
    REPORT_GENERATOR = "report_generator"


# Agent factory functions
AGENT_FACTORIES = {
    AgentType.SUPERVISOR: create_supervisor_agent,
    AgentType.MARKET_RESEARCH: create_market_research_agent,
    AgentType.PAIN_POINT_VALIDATOR: create_pain_point_validator_agent,
    AgentType.SOLUTION_FIT_ANALYZER: create_solution_fit_analyzer_agent,
    AgentType.BUSINESS_MODEL_VALIDATOR: create_business_model_validator_agent,
    AgentType.GTM_STRATEGIST: create_gtm_strategist_agent,
    AgentType.REPORT_GENERATOR: create_report_generator_agent,
}


def create_agent(
    agent_type: AgentType,
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
    multi_agent_client: Optional[MultiAgentClient] = None,
) -> BaseAgent:
    """Create an agent instance by type.
    
    Args:
        agent_type: Type of agent to create
        state_manager: State manager instance
        model_router: Model router instance
        audit_manager: Audit manager instance
        mcp_client: Optional MCP client for tool access
        multi_agent_client: Optional multi-agent client for A2A
        
    Returns:
        Configured agent instance
        
    Raises:
        ValueError: If agent type is not registered
    """
    if agent_type not in AGENT_FACTORIES:
        raise ValueError(f"Unknown agent type: {agent_type}. Available: {list(AGENT_FACTORIES.keys())}")
    
    factory = AGENT_FACTORIES[agent_type]
    
    # Call factory with appropriate arguments
    if agent_type == AgentType.SUPERVISOR:
        return factory(
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client,
            multi_agent_client=multi_agent_client
        )
    else:
        return factory(
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client
        )


def get_available_agents() -> List[AgentType]:
    """Get list of available agent types."""
    return list(AGENT_FACTORIES.keys())


def register_agent(agent_type: AgentType, factory_func) -> None:
    """Register a new agent type (for extensibility)."""
    AGENT_FACTORIES[agent_type] = factory_func


# Agent configurations for reference
AGENT_CONFIGS = {
    AgentType.SUPERVISOR: {
        "role": AgentRole.ORCHESTRATOR,
        "description": "Orchestrates validation pipeline, makes Go/No-Go decisions",
        "capabilities": ["planning", "coordination", "decision_making", "artifact_generation"],
        "default_depth": ValidationDepth.MVP,
    },
    AgentType.MARKET_RESEARCH: {
        "role": AgentRole.RESEARCHER,
        "description": "Calculates TAM/SAM/SOM, identifies trends, maps competitors",
        "capabilities": ["market_sizing", "trend_analysis", "competitor_intelligence", "financial_modeling"],
        "tools": ["web_search", "calculator", "vector_db"],
    },
    AgentType.PAIN_POINT_VALIDATOR: {
        "role": AgentRole.RESEARCHER,
        "description": "Validates problem-solution fit via Reddit/HN/reviews/interviews",
        "capabilities": ["pain_point_discovery", "wtp_detection", "interview_simulation", "sentiment_analysis"],
        "tools": ["web_search", "vector_db"],
    },
    AgentType.SOLUTION_FIT_ANALYZER: {
        "role": AgentRole.ANALYST,
        "description": "Analyzes solution fit, differentiation, and technical feasibility",
        "capabilities": ["solution_analysis", "differentiation_assessment", "feasibility_scoring"],
        "tools": ["web_search", "calculator"],
    },
    AgentType.BUSINESS_MODEL_VALIDATOR: {
        "role": AgentRole.ANALYST,
        "description": "Validates business model, unit economics, and monetization strategy",
        "capabilities": ["unit_economics", "pricing_analysis", "ltv_cac_modeling", "breakeven_analysis"],
        "tools": ["calculator", "web_search"],
    },
    AgentType.GTM_STRATEGIST: {
        "role": AgentRole.ANALYST,
        "description": "Develops go-to-market strategy and customer acquisition plan",
        "capabilities": ["channel_analysis", "acquisition_modeling", "positioning", "launch_planning"],
        "tools": ["web_search", "calculator"],
    },
    AgentType.REPORT_GENERATOR: {
        "role": AgentRole.WRITER,
        "description": "Generates comprehensive validation reports and executive summaries",
        "capabilities": ["report_generation", "executive_summary", "artifact_creation", "visualization"],
        "tools": ["file_ops", "vector_db"],
    },
}


__all__ = [
    "BaseAgent",
    "AgentConfig",
    "AgentContext",
    "AgentType",
    "ValidationDepth",
    "SupervisorAgent",
    "MarketResearchAgent",
    "PainPointValidatorAgent",
    "SolutionFitAnalyzerAgent",
    "BusinessModelValidatorAgent",
    "GTMStrategistAgent",
    "ReportGeneratorAgent",
    "create_agent",
    "get_available_agents",
    "register_agent",
    "AGENT_CONFIGS",
    # Factory functions
    "create_supervisor_agent",
    "create_market_research_agent",
    "create_pain_point_validator_agent",
    "create_solution_fit_analyzer_agent",
    "create_business_model_validator_agent",
    "create_gtm_strategist_agent",
    "create_report_generator_agent",
]