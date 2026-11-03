"""
OpenCode Plugin: Startup Validator
Startup idea generation and validation using multi-agent pipeline.
"""

# Commands
from .commands.idea_generate import IdeaGenerateCommand
from .commands.idea_validate import IdeaValidateCommand

# Skills
from .skills.market_research import MarketResearchSkill
from .skills.pain_point_validation import PainPointValidationSkill
from .skills.solution_fit import SolutionFitSkill
from .skills.business_model import BusinessModelSkill
from .skills.gtm_strategy import GTMStrategySkill
from .skills.report_generation import ReportGenerationSkill

# Agents
from .agents.supervisor import SupervisorAgent
from .agents.market_research import MarketResearchAgent
from .agents.pain_point_validator import PainPointValidatorAgent
from .agents.solution_fit_analyzer import SolutionFitAnalyzerAgent
from .agents.business_model_validator import BusinessModelValidatorAgent
from .agents.gtm_strategist import GTMStrategistAgent
from .agents.report_generator import ReportGeneratorAgent

__all__ = [
    # Commands
    "IdeaGenerateCommand",
    "IdeaValidateCommand",
    # Skills
    "MarketResearchSkill",
    "PainPointValidationSkill",
    "SolutionFitSkill",
    "BusinessModelSkill",
    "GTMStrategySkill",
    "ReportGenerationSkill",
    # Agents
    "SupervisorAgent",
    "MarketResearchAgent",
    "PainPointValidatorAgent",
    "SolutionFitAnalyzerAgent",
    "BusinessModelValidatorAgent",
    "GTMStrategistAgent",
    "ReportGeneratorAgent",
]

# Plugin metadata
PLUGIN_NAME = "startup-validator"
PLUGIN_VERSION = "1.0.0"
PLUGIN_DESCRIPTION = "Startup idea generation and validation using multi-agent pipeline"
PLUGIN_COMMANDS = ["idea-generate", "idea-validate"]
PLUGIN_SKILLS = [
    "market-research",
    "pain-point-validation",
    "solution-fit",
    "business-model",
    "gtm-strategy",
    "report-generation"
]
PLUGIN_AGENTS = [
    "supervisor",
    "market-research",
    "pain-point-validator",
    "solution-fit-analyzer",
    "business-model-validator",
    "gtm-strategist",
    "report-generator"
]