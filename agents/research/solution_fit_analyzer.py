"""Solution Fit Analyzer Agent - Analyzes solution fit, differentiation, and technical feasibility.

Evaluates how well the proposed solution addresses validated pain points,
identifies unique differentiation opportunities, and assesses technical feasibility.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
import asyncio
import logging
import json

from agents.base import BaseAgent, AgentConfig, AgentContext
from state.manager import StateManager
from models.router import ModelRouter, TaskType
from models.schemas import ProviderName
from audit.manager import AuditManager, AuditResult
from tools.mcp_client import AgentMCPClient
from state.schemas import AgentRole

logger = logging.getLogger(__name__)


@dataclass
class SolutionFitAnalysis:
    """Structured solution fit analysis."""
    problem_solution_fit_score: float = 0.0  # 0-10
    differentiation_score: float = 0.0  # 0-10
    feasibility_score: float = 0.0  # 0-10
    overall_fit_score: float = 0.0  # 0-10
    
    feature_gaps: List[str] = field(default_factory=list)
    unique_differentiators: List[str] = field(default_factory=list)
    competitive_advantages: List[str] = field(default_factory=list)
    technical_risks: List[str] = field(default_factory=list)
    implementation_complexity: str = "medium"  # low, medium, high
    time_to_mvp_months: int = 6
    required_team_skills: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    confidence: float = 0.0


@dataclass
class FeatureAnalysis:
    """Individual feature analysis."""
    name: str
    description: str
    pain_point_addressed: str
    impact_score: float  # 1-10
    effort_score: float  # 1-10 (inverse - lower is better)
    differentiation_potential: float  # 1-10
    technical_risk: float  # 1-10
    priority: str = "medium"  # high, medium, low
    rationale: str = ""


class SolutionFitAnalyzerAgent(BaseAgent):
    """Agent for analyzing solution fit, differentiation, and feasibility."""

    def __init__(
        self,
        config: AgentConfig,
        state_manager: StateManager,
        model_router: ModelRouter,
        audit_manager: AuditManager,
        mcp_client: Optional[AgentMCPClient] = None,
        a2a_client: Optional[Any] = None,
    ):
        super().__init__(
            config=config,
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client,
            a2a_client=a2a_client
        )

    async def execute(self, context: AgentContext) -> Dict[str, Any]:
        """Execute solution fit analysis."""
        idea = context.input_data.get("idea", "")
        depth = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        validated_pain_points = context.input_data.get("validated_pain_points", [])
        market_data = context.input_data.get("market_data", {})
        competitors = context.input_data.get("competitors", [])

        logger.info(f"Starting solution fit analysis for: {idea}")

        # 1. Extract proposed solution from idea
        solution = await self._extract_solution(idea)

        # 2. Analyze feature-to-pain-point mapping
        features = await self._analyze_features(solution, validated_pain_points, market_data)

        # 3. Calculate problem-solution fit
        fit_score = self._calculate_fit_score(features, validated_pain_points)

        # 4. Analyze differentiation vs competitors
        differentiation = await self._analyze_differentiation(solution, features, competitors, market_data)

        # 5. Assess technical feasibility
        feasibility = await self._assess_feasibility(solution, features, depth)

        # 6. Prioritize features for MVP
        prioritized = self._prioritize_features(features, fit_score, differentiation, feasibility)

        # 7. Generate implementation roadmap
        roadmap = self._generate_roadmap(prioritized, feasibility)

        # Compile results
        result = {
            "idea": idea,
            "proposed_solution": solution,
            "solution_fit_analysis": {
                "problem_solution_fit_score": fit_score,
                "differentiation_score": differentiation.get("score", 0),
                "feasibility_score": feasibility.get("score", 0),
                "overall_fit_score": (fit_score + differentiation.get("score", 0) + feasibility.get("score", 0)) / 3,
            },
            "features": [
                {
                    "name": f.name,
                    "description": f.description,
                    "pain_point_addressed": f.pain_point_addressed,
                    "impact_score": f.impact_score,
                    "effort_score": f.effort_score,
                    "differentiation_potential": f.differentiation_potential,
                    "technical_risk": f.technical_risk,
                    "priority": f.priority,
                    "rationale": f.rationale,
                }
                for f in prioritized
            ],
            "unique_differentiators": differentiation.get("unique_differentiators", []),
            "competitive_advantages": differentiation.get("competitive_advantages", []),
            "technical_risks": feasibility.get("technical_risks", []),
            "implementation_complexity": feasibility.get("implementation_complexity", "medium"),
            "time_to_mvp_months": feasibility.get("time_to_mvp_months", 6),
            "required_team_skills": feasibility.get("required_team_skills", []),
            "dependencies": feasibility.get("dependencies", []),
            "roadmap": roadmap,
            "confidence": min(len(validated_pain_points) * 0.15 + len(features) * 0.1, 1.0),
            "completed_at": datetime.utcnow().isoformat(),
        }

        # Save findings
        self._save_findings(result)

        return {"output": result}

    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate solution fit analysis output."""
        analysis_output = output.get("output", {})
        fit = analysis_output.get("solution_fit_analysis", {})

        summary = f"""
        Solution Fit Analysis for: {analysis_output.get('idea', 'Unknown')}
        Problem-Solution Fit: {fit.get('problem_solution_fit_score', 0):.1f}/10
        Differentiation: {fit.get('differentiation_score', 0):.1f}/10
        Feasibility: {fit.get('feasibility_score', 0):.1f}/10
        Overall Fit: {fit.get('overall_fit_score', 0):.1f}/10
        Features Analyzed: {len(analysis_output.get('features', []))}
        MVP Timeline: {analysis_output.get('time_to_mvp_months', 0)} months
        """

        return await self.audit_output(
            prompt=f"Solution fit analysis for startup idea",
            output=summary,
            task_id=self.task_id
        )

    async def _extract_solution(self, idea: str) -> Dict[str, Any]:
        """Extract and structure the proposed solution from the idea."""
        prompt = f"""Extract the proposed solution from this startup idea:

Idea: {idea}

Identify:
1. Core product/service description
2. Target user persona
3. Key value proposition
4. Primary features implied
5. Business model hints (SaaS, marketplace, etc.)

Return ONLY a JSON object:
{{
  "core_description": "one sentence",
  "target_user": "description",
  "value_proposition": "statement",
  "implied_features": ["feature1", "feature2", ...],
  "business_model_type": "SaaS|marketplace|ecommerce|platform|other"
}}"""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "core_description": {"type": "string"},
                    "target_user": {"type": "string"},
                    "value_proposition": {"type": "string"},
                    "implied_features": {"type": "array", "items": {"type": "string"}},
                    "business_model_type": {"type": "string"}
                }
            }
        )

        if isinstance(response, dict):
            return response

        return {
            "core_description": idea[:200],
            "target_user": "unknown",
            "value_proposition": "unknown",
            "implied_features": [],
            "business_model_type": "SaaS"
        }

    async def _analyze_features(
        self,
        solution: Dict[str, Any],
        validated_pain_points: List[str],
        market_data: Dict[str, Any]
    ) -> List[FeatureAnalysis]:
        """Analyze each feature against pain points and market context."""
        implied_features = solution.get("implied_features", [])

        if not implied_features:
            # Generate features from pain points
            implied_features = await self._generate_features_from_pain_points(validated_pain_points)

        features = []

        for feature_name in implied_features[:12]:  # Limit to 12 features
            try:
                feature = await self._analyze_single_feature(
                    feature_name, solution, validated_pain_points, market_data
                )
                features.append(feature)
            except Exception as e:
                logger.warning(f"Failed to analyze feature {feature_name}: {e}")

        return features

    async def _generate_features_from_pain_points(self, pain_points: List[str]) -> List[str]:
        """Generate feature ideas from validated pain points."""
        if not pain_points:
            return ["Core workflow automation", "Analytics dashboard", "Integration API", "User management"]

        prompt = f"""Generate 6-8 specific feature ideas that address these validated pain points:

Pain Points: {', '.join(pain_points[:8])}

Features should be:
- Specific and actionable
- Directly address a pain point
- Differentiated from common solutions
- Feasible for MVP

Return ONLY a JSON array of feature names."""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={"type": "array", "items": {"type": "string"}}
        )

        if isinstance(response, list):
            return response[:8]

        return [f"Automated {p}" for p in pain_points[:5]]

    async def _analyze_single_feature(
        self,
        feature_name: str,
        solution: Dict[str, Any],
        pain_points: List[str],
        market_data: Dict[str, Any]
    ) -> FeatureAnalysis:
        """Analyze a single feature in depth."""
        prompt = f"""Analyze this feature for a startup solution:

Solution: {solution.get('core_description', 'N/A')}
Value Proposition: {solution.get('value_proposition', 'N/A')}
Feature: {feature_name}
Validated Pain Points: {', '.join(pain_points[:5])}
Market Context: {market_data.get('market_maturity', 'unknown')} market, {market_data.get('market_growth_rate', 0):.0%} growth

Score each dimension 1-10:
1. IMPACT: How much does this solve a validated pain point?
2. EFFORT: Engineering effort (1=low effort, 10=high effort) 
3. DIFFERENTIATION: How unique vs competitors?
4. TECHNICAL_RISK: Technical uncertainty (1=low risk, 10=high risk)

Return ONLY a JSON object:
{{
  "description": "detailed feature description",
  "pain_point_addressed": "which pain point this solves",
  "impact_score": 7,
  "effort_score": 5,
  "differentiation_potential": 6,
  "technical_risk": 3,
  "priority": "high|medium|low",
  "rationale": "why this priority"
}}"""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "pain_point_addressed": {"type": "string"},
                    "impact_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "effort_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "differentiation_potential": {"type": "number", "minimum": 1, "maximum": 10},
                    "technical_risk": {"type": "number", "minimum": 1, "maximum": 10},
                    "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                    "rationale": {"type": "string"}
                }
            }
        )

        if isinstance(response, dict):
            return FeatureAnalysis(
                name=feature_name,
                description=response.get("description", ""),
                pain_point_addressed=response.get("pain_point_addressed", ""),
                impact_score=response.get("impact_score", 5),
                effort_score=response.get("effort_score", 5),
                differentiation_potential=response.get("differentiation_potential", 5),
                technical_risk=response.get("technical_risk", 5),
                priority=response.get("priority", "medium"),
                rationale=response.get("rationale", "")
            )

        # Fallback
        return FeatureAnalysis(
            name=feature_name,
            description=f"Implementation of {feature_name}",
            pain_point_addressed=pain_points[0] if pain_points else "General",
            impact_score=6,
            effort_score=5,
            differentiation_potential=5,
            technical_risk=4,
            priority="medium",
            rationale="Default analysis"
        )

    def _calculate_fit_score(
        self,
        features: List[FeatureAnalysis],
        pain_points: List[str]
    ) -> float:
        """Calculate problem-solution fit score (0-10)."""
        if not features or not pain_points:
            return 0.0

        # Score based on coverage of pain points
        addressed_pains = set(f.pain_point_addressed for f in features)
        coverage = len(addressed_pains & set(pain_points)) / max(len(pain_points), 1)

        # Score based on feature impact
        avg_impact = sum(f.impact_score for f in features) / len(features)
        impact_normalized = avg_impact / 10

        # Weighted combination
        fit_score = (coverage * 0.6 + impact_normalized * 0.4) * 10
        return min(fit_score, 10.0)

    async def _analyze_differentiation(
        self,
        solution: Dict[str, Any],
        features: List[FeatureAnalysis],
        competitors: List[Dict[str, Any]],
        market_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze competitive differentiation."""
        if not competitors:
            return await self._generate_differentiation_no_competitors(solution, features)

        prompt = f"""Analyze differentiation opportunities for this solution:

Solution: {solution.get('core_description', 'N/A')}
Features: {', '.join([f.name for f in features[:8]])}
Competitors: {json.dumps([{'name': c.get('name', ''), 'products': c.get('key_products', [])} for c in competitors[:8]], indent=2)}
Market: {market_data.get('market_maturity', 'unknown')} market

Identify:
1. Unique differentiators (features/combinations competitors lack)
2. Competitive advantages (moats, network effects, IP, etc.)
3. Differentiation score 1-10

Return ONLY a JSON object:
{{
  "unique_differentiators": ["diff1", "diff2", ...],
  "competitive_advantages": ["adv1", "adv2", ...],
  "score": 7,
  "reasoning": "explanation"
}}"""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "unique_differentiators": {"type": "array", "items": {"type": "string"}},
                    "competitive_advantages": {"type": "array", "items": {"type": "string"}},
                    "score": {"type": "number", "minimum": 1, "maximum": 10},
                    "reasoning": {"type": "string"}
                }
            }
        )

        if isinstance(response, dict):
            return response

        return {
            "unique_differentiators": [],
            "competitive_advantages": [],
            "score": 5.0,
            "reasoning": "Insufficient competitor data"
        }

    async def _generate_differentiation_no_competitors(
        self,
        solution: Dict[str, Any],
        features: List[FeatureAnalysis]
    ) -> Dict[str, Any]:
        """Generate differentiation when no competitors found."""
        high_diff_features = [f for f in features if f.differentiation_potential >= 7]

        return {
            "unique_differentiators": [f.name for f in high_diff_features[:5]],
            "competitive_advantages": ["First-mover advantage in niche", "Deep pain-point focus"],
            "score": 6.0,
            "reasoning": "Limited competitor data; differentiation based on feature uniqueness"
        }

    async def _assess_feasibility(
        self,
        solution: Dict[str, Any],
        features: List[FeatureAnalysis],
        depth: str
    ) -> Dict[str, Any]:
        """Assess technical feasibility."""
        high_risk_features = [f for f in features if f.technical_risk >= 7]
        high_effort_features = [f for f in features if f.effort_score >= 7]

        # Use calculator for complexity estimation
        total_effort = sum(f.effort_score for f in features)
        avg_risk = sum(f.technical_risk for f in features) / len(features) if features else 5

        # Estimate timeline
        base_months = 3
        effort_months = total_effort * 0.3
        risk_buffer = len(high_risk_features) * 1.5
        time_to_mvp = int(base_months + effort_months + risk_buffer)

        # Determine complexity
        if total_effort > 60 or len(high_risk_features) > 3:
            complexity = "high"
        elif total_effort > 35 or len(high_risk_features) > 1:
            complexity = "medium"
        else:
            complexity = "low"

        # Required skills
        skill_keywords = set()
        for f in features:
            desc = f.description.lower()
            if any(kw in desc for kw in ["ml", "ai", "model", "neural", "llm"]):
                skill_keywords.add("Machine Learning Engineering")
            if any(kw in desc for kw in ["api", "integration", "webhook"]):
                skill_keywords.add("Backend/API Development")
            if any(kw in desc for kw in ["real-time", "websocket", "streaming"]):
                skill_keywords.add("Real-time Systems")
            if any(kw in desc for kw in ["dashboard", "visualization", "frontend", "ui"]):
                skill_keywords.add("Frontend/Visualization")
            if any(kw in desc for kw in ["database", "storage", "query"]):
                skill_keywords.add("Database Engineering")
            if any(kw in desc for kw in ["auth", "security", "permission"]):
                skill_keywords.add("Security/Authentication")

        # Dependencies
        deps = []
        if any("ml" in f.description.lower() or "ai" in f.description.lower() for f in features):
            deps.append("GPU infrastructure for ML training/inference")
        if any("api" in f.description.lower() for f in features):
            deps.append("Third-party API access and rate limits")
        if any("real-time" in f.description.lower() for f in features):
            deps.append("WebSocket infrastructure")
        deps.extend(["Cloud hosting (AWS/GCP/Azure)", "CI/CD pipeline", "Monitoring/observability"])

        return {
            "score": max(10 - avg_risk - (total_effort / 10), 1),
            "technical_risks": [f.name for f in high_risk_features[:5]],
            "implementation_complexity": complexity,
            "time_to_mvp_months": min(time_to_mvp, 18),
            "required_team_skills": list(skill_keywords) or ["Full-stack Development", "DevOps"],
            "dependencies": deps[:8],
            "high_effort_features": [f.name for f in high_effort_features[:3]],
            "total_effort_score": total_effort
        }

    def _prioritize_features(
        self,
        features: List[FeatureAnalysis],
        fit_score: float,
        differentiation: Dict[str, Any],
        feasibility: Dict[str, Any]
    ) -> List[FeatureAnalysis]:
        """Prioritize features for MVP using RICE-like scoring."""
        for f in features:
            # RICE: Reach * Impact * Confidence / Effort
            reach = 5  # Assume medium reach for all
            impact = f.impact_score
            confidence = min(fit_score / 10, 1.0) * (f.differentiation_potential / 10)
            effort = max(f.effort_score, 1)

            rice_score = (reach * impact * confidence) / effort
            f.__dict__['rice_score'] = rice_score

        # Sort by RICE score descending
        return sorted(features, key=lambda x: x.__dict__.get('rice_score', 0), reverse=True)

    def _generate_roadmap(
        self,
        prioritized: List[FeatureAnalysis],
        feasibility: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate implementation roadmap."""
        mvp_features = [f for f in prioritized if f.priority == "high"][:5]
        v1_features = [f for f in prioritized if f.priority == "medium"][:5]
        later_features = [f for f in prioritized if f.priority == "low"][:5]

        time_to_mvp = feasibility.get("time_to_mvp_months", 6)

        return {
            "mvp": {
                "timeline_months": time_to_mvp,
                "features": [f.name for f in mvp_features],
                "focus": "Core pain point resolution with minimum viable differentiation"
            },
            "v1": {
                "timeline_months": time_to_mvp + 3,
                "features": [f.name for f in v1_features],
                "focus": "Full differentiation, polish, and early scaling"
            },
            "v2_plus": {
                "timeline_months": time_to_mvp + 9,
                "features": [f.name for f in later_features],
                "focus": "Advanced features, platform expansion, enterprise readiness"
            },
            "milestones": [
                {"month": time_to_mvp // 3, "milestone": "Technical prototype"},
                {"month": time_to_mvp * 2 // 3, "milestone": "Alpha with design partners"},
                {"month": time_to_mvp, "milestone": "MVP launch"},
                {"month": time_to_mvp + 2, "milestone": "Product-market fit signals"},
                {"month": time_to_mvp + 6, "milestone": "V1 release with full differentiation"}
            ]
        }

    def _save_findings(self, result: Dict[str, Any]) -> None:
        """Save key findings to knowledge base."""
        if not self._session_id or not self._agent_id:
            return

        fit = result.get("solution_fit_analysis", {})

        self.save_research_finding(
            finding=f"Solution Fit: {fit.get('problem_solution_fit_score', 0):.1f}/10, "
                    f"Differentiation: {fit.get('differentiation_score', 0):.1f}/10, "
                    f"Feasibility: {fit.get('feasibility_score', 0):.1f}/10",
            source="solution_fit_analyzer",
            topic="solution_fit",
            confidence=result.get("confidence", 0.5),
            metadata={"overall_fit": fit.get("overall_fit_score", 0)}
        )

        for diff in result.get("unique_differentiators", [])[:5]:
            self.save_research_finding(
                finding=f"Differentiator: {diff}",
                source="solution_fit_analyzer",
                topic="differentiation",
                confidence=0.7
            )

        for risk in result.get("technical_risks", [])[:5]:
            self.save_research_finding(
                finding=f"Technical Risk: {risk}",
                source="solution_fit_analyzer",
                topic="technical_risks",
                confidence=0.8
            )


def create_solution_fit_analyzer_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
) -> SolutionFitAnalyzerAgent:
    """Create a configured solution fit analyzer agent."""
    config = AgentConfig(
        role=AgentRole.ANALYST,
        name="solution_fit_analyzer",
        system_prompt="""You are a Solution Fit Analyzer Agent specializing in product-market fit validation.
Your role is to evaluate how well a proposed solution addresses validated pain points,
identify unique differentiation opportunities, and assess technical feasibility.

Key responsibilities:
1. Map features to validated pain points (problem-solution fit)
2. Identify unique differentiators vs competitors
3. Assess technical feasibility and implementation complexity
4. Prioritize features for MVP using impact/effort analysis
5. Generate implementation roadmap with milestones

Methodology:
- Use validated pain points from Pain Point Validator as ground truth
- Research competitor feature gaps for differentiation opportunities
- Score features on Impact, Effort, Differentiation, Technical Risk
- Apply RICE prioritization for MVP scoping
- Estimate timeline and team requirements

Red flags:
- Features that don't map to validated pain points
- High technical risk with low differentiation
- Over-scoped MVP (>6 months)
- No clear competitive moat

Output: Structured analysis with scores, feature priorities, and roadmap.""",
        task_type=TaskType.COMPLEX,
        temperature=0.4,
    )

    return SolutionFitAnalyzerAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client
    )