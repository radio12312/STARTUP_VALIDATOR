"""
Agent Card Factory

Factory for creating AgentCard instances for all agent types in the startup agent system.
"""

from __future__ import annotations

from typing import Dict, List, Optional
from urllib.parse import urljoin

from a2a.protocol import (
    AgentCard,
    AgentCapabilities,
    AgentSkill,
    AgentSkillCategory,
    TransportType,
)


def create_agent_card(
    name: str,
    description: str,
    url: str,
    skills: List[AgentSkill],
    version: str = "1.0.0",
    streaming: bool = True,
    push_notifications: bool = False,
    metadata: Optional[Dict] = None,
) -> AgentCard:
    """Create an AgentCard with common defaults."""
    return AgentCard(
        name=name,
        description=description,
        url=url,
        version=version,
        protocolVersion="1.0",
        capabilities=AgentCapabilities(
            streaming=streaming,
            pushNotifications=push_notifications,
            stateTransitionHistory=True,
            multiTurn=True,
            parallelTasks=False,
        ),
        skills=skills,
        defaultInputModes=["text", "data"],
        defaultOutputModes=["text", "data", "file"],
        metadata=metadata or {},
    )


# --- Supervisor Agent Card ---

def create_supervisor_agent_card(base_url: str, port: int = 8000) -> AgentCard:
    """Create the supervisor agent card."""
    skills = [
        AgentSkill(
            id="orchestrate_validation",
            name="Orchestrate Startup Validation",
            description="Coordinate multi-agent validation pipeline for startup ideas",
            tags=["orchestration", "validation", "pipeline", "multi-agent"],
            categories=[AgentSkillCategory.ORCHESTRATION, AgentSkillCategory.PLANNING],
            examples=[
                "Validate my SaaS idea for B2B project management tool",
                "Run full validation on AI-powered fitness app concept",
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "idea": {"type": "string", "description": "Startup idea description"},
                    "depth": {
                        "type": "string",
                        "enum": ["quick", "standard", "deep"],
                        "default": "standard",
                        "description": "Validation depth"
                    },
                    "focus_areas": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific areas to focus on"
                    }
                },
                "required": ["idea"]
            }
        ),
        AgentSkill(
            id="aggregate_results",
            name="Aggregate Validation Results",
            description="Collect and synthesize results from all validation agents",
            tags=["aggregation", "synthesis", "reporting"],
            categories=[AgentSkillCategory.ANALYSIS],
            examples=[
                "Compile validation report from all agents",
                "Generate executive summary of findings"
            ],
            inputModes=["data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="manage_workflow",
            name="Manage Validation Workflow",
            description="Control and monitor the validation workflow execution",
            tags=["workflow", "management", "monitoring"],
            categories=[AgentSkillCategory.ORCHESTRATION, AgentSkillCategory.MONITORING],
            examples=[
                "Check validation progress",
                "Cancel running validation"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="Supervisor Agent",
        description="Orchestrates the multi-agent startup validation pipeline, coordinating market research, "
                    "pain point validation, solution fit analysis, business model validation, and GTM strategy.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        push_notifications=False,
        metadata={
            "agent_type": "supervisor",
            "port": port,
            "coordinates": ["market_research", "pain_point_validator", "solution_fit_analyzer",
                          "business_model_validator", "gtm_strategist", "report_generator"]
        }
    )


# --- Market Research Agent Card ---

def create_market_research_agent_card(base_url: str, port: int = 8001) -> AgentCard:
    """Create the market research agent card."""
    skills = [
        AgentSkill(
            id="market_sizing",
            name="Market Sizing Analysis",
            description="Calculate TAM, SAM, SOM for the target market",
            tags=["market-sizing", "tam", "sam", "som", "estimation"],
            categories=[AgentSkillCategory.RESEARCH, AgentSkillCategory.ANALYSIS],
            examples=[
                "Estimate market size for B2B SaaS in project management",
                "Calculate TAM for AI fitness app in North America"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "market_description": {"type": "string"},
                    "geography": {"type": "string", "default": "global"},
                    "time_horizon": {"type": "string", "default": "5_years"}
                },
                "required": ["market_description"]
            }
        ),
        AgentSkill(
            id="competitor_analysis",
            name="Competitor Analysis",
            description="Identify and analyze direct and indirect competitors",
            tags=["competitors", "competitive-analysis", "benchmarking"],
            categories=[AgentSkillCategory.RESEARCH, AgentSkillCategory.ANALYSIS],
            examples=[
                "Analyze competitors for project management SaaS",
                "Find indirect competitors for AI fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="trend_analysis",
            name="Market Trend Analysis",
            description="Identify market trends, growth drivers, and barriers",
            tags=["trends", "growth-drivers", "market-dynamics"],
            categories=[AgentSkillCategory.RESEARCH, AgentSkillCategory.ANALYSIS],
            examples=[
                "Identify trends in B2B SaaS market",
                "Analyze growth drivers for health tech"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="customer_segmentation",
            name="Customer Segmentation",
            description="Define and size customer segments with personas",
            tags=["segmentation", "personas", "target-audience"],
            categories=[AgentSkillCategory.RESEARCH, AgentSkillCategory.ANALYSIS],
            examples=[
                "Segment customers for project management tool",
                "Create personas for fitness app users"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="Market Research Agent",
        description="Performs comprehensive market research including market sizing (TAM/SAM/SOM), "
                    "competitor analysis, trend identification, and customer segmentation.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        metadata={"agent_type": "market_research", "port": port}
    )


# --- Pain Point Validator Agent Card ---

def create_pain_point_validator_agent_card(base_url: str, port: int = 8002) -> AgentCard:
    """Create the pain point validator agent card."""
    skills = [
        AgentSkill(
            id="problem_validation",
            name="Problem Validation",
            description="Validate that the problem exists and is significant",
            tags=["problem-validation", "pain-points", "customer-discovery"],
            categories=[AgentSkillCategory.VALIDATION, AgentSkillCategory.RESEARCH],
            examples=[
                "Validate pain points for project management tool",
                "Confirm problem significance for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "problem_statement": {"type": "string"},
                    "target_segments": {"type": "array", "items": {"type": "string"}},
                    "validation_method": {"type": "string", "enum": ["survey", "interview", "data", "mixed"], "default": "mixed"}
                },
                "required": ["problem_statement"]
            }
        ),
        AgentSkill(
            id="willingness_to_pay",
            name="Willingness to Pay Analysis",
            description="Assess customer willingness and ability to pay for a solution",
            tags=["willingness-to-pay", "pricing", "value-assessment"],
            categories=[AgentSkillCategory.VALIDATION, AgentSkillCategory.ANALYSIS],
            examples=[
                "Assess WTP for project management SaaS",
                "Determine pricing tolerance for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="urgency_assessment",
            name="Urgency Assessment",
            description="Evaluate how urgently customers need a solution",
            tags=["urgency", "priority", "buying-trigger"],
            categories=[AgentSkillCategory.VALIDATION],
            examples=[
                "Assess urgency for project management solution",
                "Evaluate buying triggers for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="Pain Point Validator Agent",
        description="Validates problem significance, assesses willingness to pay, and evaluates "
                    "urgency of customer pain points through structured validation frameworks.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        metadata={"agent_type": "pain_point_validator", "port": port}
    )


# --- Solution Fit Analyzer Agent Card ---

def create_solution_fit_analyzer_agent_card(base_url: str, port: int = 8003) -> AgentCard:
    """Create the solution fit analyzer agent card."""
    skills = [
        AgentSkill(
            id="solution_fit_analysis",
            name="Solution-Fit Analysis",
            description="Analyze how well the proposed solution addresses validated pain points",
            tags=["solution-fit", "product-market-fit", "value-proposition"],
            categories=[AgentSkillCategory.ANALYSIS, AgentSkillCategory.VALIDATION],
            examples=[
                "Analyze fit of project management features to pain points",
                "Evaluate fitness app solution against user needs"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "solution_description": {"type": "string"},
                    "validated_pain_points": {"type": "array", "items": {"type": "string"}},
                    "target_segments": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["solution_description", "validated_pain_points"]
            }
        ),
        AgentSkill(
            id="differentiation_analysis",
            name="Differentiation Analysis",
            description="Identify unique value proposition and competitive differentiation",
            tags=["differentiation", "unique-value-prop", "competitive-advantage"],
            categories=[AgentSkillCategory.ANALYSIS],
            examples=[
                "Find differentiation for project management tool",
                "Identify unique features for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="feature_prioritization",
            name="Feature Prioritization",
            description="Prioritize features based on impact and effort",
            tags=["prioritization", "roadmap", "mvp"],
            categories=[AgentSkillCategory.PLANNING, AgentSkillCategory.ANALYSIS],
            examples=[
                "Prioritize MVP features for SaaS",
                "Rank fitness app features by impact"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="Solution Fit Analyzer Agent",
        description="Analyzes solution-fit to validated pain points, identifies differentiation "
                    "opportunities, and prioritizes features for maximum impact.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        metadata={"agent_type": "solution_fit_analyzer", "port": port}
    )


# --- Business Model Validator Agent Card ---

def create_business_model_validator_agent_card(base_url: str, port: int = 8004) -> AgentCard:
    """Create the business model validator agent card."""
    skills = [
        AgentSkill(
            id="business_model_canvas",
            name="Business Model Canvas Validation",
            description="Validate all 9 building blocks of the business model canvas",
            tags=["business-model", "canvas", "validation", "bmc"],
            categories=[AgentSkillCategory.VALIDATION, AgentSkillCategory.ANALYSIS],
            examples=[
                "Validate BMC for SaaS startup",
                "Check business model for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "canvas_data": {"type": "object"},
                    "market_data": {"type": "object"},
                    "financial_assumptions": {"type": "object"}
                },
                "required": ["canvas_data"]
            }
        ),
        AgentSkill(
            id="unit_economics",
            name="Unit Economics Analysis",
            description="Analyze CAC, LTV, payback period, and profitability",
            tags=["unit-economics", "cac", "ltv", "payback", "profitability"],
            categories=[AgentSkillCategory.ANALYSIS, AgentSkillCategory.VALIDATION],
            examples=[
                "Calculate unit economics for B2B SaaS",
                "Analyze LTV/CAC for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="pricing_strategy",
            name="Pricing Strategy Validation",
            description="Validate pricing model, tiers, and revenue projections",
            tags=["pricing", "revenue-model", "monetization"],
            categories=[AgentSkillCategory.ANALYSIS, AgentSkillCategory.PLANNING],
            examples=[
                "Validate subscription pricing for SaaS",
                "Optimize freemium model for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="financial_projections",
            name="Financial Projections",
            description="Create and validate financial forecasts and runway calculations",
            tags=["financials", "projections", "runway", "fundraising"],
            categories=[AgentSkillCategory.ANALYSIS, AgentSkillCategory.PLANNING],
            examples=[
                "Project 3-year financials for SaaS",
                "Calculate runway for fitness startup"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="Business Model Validator Agent",
        description="Validates business model canvas, analyzes unit economics, validates pricing "
                    "strategy, and creates financial projections for startup viability.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        metadata={"agent_type": "business_model_validator", "port": port}
    )


# --- GTM Strategist Agent Card ---

def create_gtm_strategist_agent_card(base_url: str, port: int = 8005) -> AgentCard:
    """Create the GTM strategist agent card."""
    skills = [
        AgentSkill(
            id="gtm_strategy",
            name="Go-to-Market Strategy",
            description="Develop comprehensive GTM strategy including channels, positioning, and launch plan",
            tags=["gtm", "go-to-market", "launch", "channels", "positioning"],
            categories=[AgentSkillCategory.PLANNING, AgentSkillCategory.EXECUTION],
            examples=[
                "Create GTM strategy for B2B SaaS launch",
                "Plan launch for consumer fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "target_market": {"type": "string"},
                    "product_type": {"type": "string", "enum": ["B2B", "B2C", "B2B2C"]},
                    "launch_timeline": {"type": "string"},
                    "budget_range": {"type": "string"}
                },
                "required": ["target_market", "product_type"]
            }
        ),
        AgentSkill(
            id="channel_strategy",
            name="Channel Strategy",
            description="Identify and prioritize customer acquisition channels",
            tags=["channels", "acquisition", "marketing-channels", "distribution"],
            categories=[AgentSkillCategory.PLANNING, AgentSkillCategory.EXECUTION],
            examples=[
                "Identify channels for B2B SaaS",
                "Prioritize channels for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
        AgentSkill(
            id="positioning_messaging",
            name="Positioning & Messaging",
            description="Develop positioning statement and key messaging framework",
            tags=["positioning", "messaging", "brand", "value-prop"],
            categories=[AgentSkillCategory.PLANNING, AgentSkillCategory.COMMUNICATION],
            examples=[
                "Create positioning for project management tool",
                "Develop messaging for fitness app"
            ],
            inputModes=["text", "data"],
            outputModes=["text", "data", "file"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="GTM Strategist Agent",
        description="Develops go-to-market strategy including channel selection, positioning, "
                    "messaging, and launch planning for startup market entry.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        metadata={"agent_type": "gtm_strategist", "port": port}
    )


# --- Report Generator Agent Card ---

def create_report_generator_agent_card(base_url: str, port: int = 8006) -> AgentCard:
    """Create the report generator agent card."""
    skills = [
        AgentSkill(
            id="generate_report",
            name="Generate Validation Report",
            description="Compile comprehensive validation report from all agent outputs",
            tags=["reporting", "compilation", "executive-summary"],
            categories=[AgentSkillCategory.COMMUNICATION, AgentSkillCategory.ANALYSIS],
            examples=[
                "Generate full validation report",
                "Create executive summary for investors"
            ],
            inputModes=["data"],
            outputModes=["text", "data", "file"],
            parameters={
                "type": "object",
                "properties": {
                    "agent_results": {"type": "object"},
                    "format": {"type": "string", "enum": ["markdown", "pdf", "html", "json"], "default": "markdown"},
                    "audience": {"type": "string", "enum": ["internal", "investors", "team"], "default": "internal"}
                },
                "required": ["agent_results"]
            }
        ),
        AgentSkill(
            id="create_presentation",
            name="Create Presentation",
            description="Create slide deck presentation from validation results",
            tags=["presentation", "slides", "pitch-deck"],
            categories=[AgentSkillCategory.COMMUNICATION],
            examples=[
                "Create investor pitch deck",
                "Generate team alignment presentation"
            ],
            inputModes=["data"],
            outputModes=["file"],
        ),
        AgentSkill(
            id="export_data",
            name="Export Raw Data",
            description="Export structured data for further analysis",
            tags=["export", "data", "csv", "json"],
            categories=[AgentSkillCategory.DATA_PROCESSING],
            examples=[
                "Export validation data to CSV",
                "Get raw JSON for custom analysis"
            ],
            inputModes=["data"],
            outputModes=["file"],
        ),
    ]

    url = f"{base_url}:{port}"
    return create_agent_card(
        name="Report Generator Agent",
        description="Generates comprehensive validation reports, presentations, and data exports "
                    "from multi-agent validation results.",
        url=url,
        skills=skills,
        version="1.0.0",
        streaming=True,
        metadata={"agent_type": "report_generator", "port": port}
    )


# --- Agent Card Registry ---

AGENT_CARD_FACTORIES = {
    "supervisor": create_supervisor_agent_card,
    "market_research": create_market_research_agent_card,
    "pain_point_validator": create_pain_point_validator_agent_card,
    "solution_fit_analyzer": create_solution_fit_analyzer_agent_card,
    "business_model_validator": create_business_model_validator_agent_card,
    "gtm_strategist": create_gtm_strategist_agent_card,
    "report_generator": create_report_generator_agent_card,
}


def get_agent_card(agent_type: str, base_url: str = "http://localhost", port: Optional[int] = None) -> AgentCard:
    """Get an agent card by type."""
    if agent_type not in AGENT_CARD_FACTORIES:
        raise ValueError(f"Unknown agent type: {agent_type}. Available: {list(AGENT_CARD_FACTORIES.keys())}")

    factory = AGENT_CARD_FACTORIES[agent_type]

    # Default ports for each agent type
    default_ports = {
        "supervisor": 8000,
        "market_research": 8001,
        "pain_point_validator": 8002,
        "solution_fit_analyzer": 8003,
        "business_model_validator": 8004,
        "gtm_strategist": 8005,
        "report_generator": 8006,
    }

    if port is None:
        port = default_ports.get(agent_type, 8000)

    return factory(base_url, port)


def get_all_agent_cards(base_url: str = "http://localhost") -> Dict[str, AgentCard]:
    """Get all agent cards."""
    return {
        agent_type: factory(base_url)
        for agent_type, factory in AGENT_CARD_FACTORIES.items()
    }