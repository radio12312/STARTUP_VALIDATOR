"""Business Model Validator Agent - Validates business model, unit economics, and monetization strategy.

Analyzes business model canvas, calculates unit economics (CAC, LTV, payback),
validates pricing strategy, and creates financial projections.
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
class BusinessModelValidation:
    """Structured business model validation result."""
    canvas_score: float = 0.0  # 0-10
    unit_economics_score: float = 0.0  # 0-10
    pricing_score: float = 0.0  # 0-10
    financial_viability_score: float = 0.0  # 0-10
    overall_score: float = 0.0  # 0-10
    
    canvas: Dict[str, Any] = field(default_factory=dict)
    unit_economics: Dict[str, Any] = field(default_factory=dict)
    pricing_analysis: Dict[str, Any] = field(default_factory=dict)
    financial_projections: Dict[str, Any] = field(default_factory=dict)
    risks: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    confidence: float = 0.0


@dataclass
class CanvasBlock:
    """Business Model Canvas building block."""
    name: str
    content: str
    validated: bool = False
    evidence: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)
    score: float = 0.0  # 0-10


class BusinessModelValidatorAgent(BaseAgent):
    """Agent for validating business model, unit economics, and financial viability."""

    CANVAS_BLOCKS = [
        "customer_segments",
        "value_propositions", 
        "channels",
        "customer_relationships",
        "revenue_streams",
        "key_resources",
        "key_activities",
        "key_partnerships",
        "cost_structure"
    ]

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
        """Execute business model validation."""
        idea = context.input_data.get("idea", "")
        depth = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        market_data = context.input_data.get("market_data", {})
        competitors = context.input_data.get("competitors", [])
        solution_fit = context.input_data.get("solution_fit", {})
        pain_points = context.input_data.get("validated_pain_points", [])

        logger.info(f"Starting business model validation for: {idea}")

        # 1. Build/validate Business Model Canvas
        canvas = await self._validate_canvas(idea, market_data, competitors, solution_fit, pain_points)

        # 2. Calculate unit economics
        unit_economics = await self._calculate_unit_economics(idea, canvas, market_data, competitors)

        # 3. Validate pricing strategy
        pricing = await self._validate_pricing(idea, canvas, unit_economics, market_data, competitors)

        # 4. Create financial projections
        projections = await self._create_financial_projections(
            idea, canvas, unit_economics, pricing, market_data, depth
        )

        # 5. Calculate overall scores
        scores = self._calculate_scores(canvas, unit_economics, pricing, projections)

        # 6. Identify risks and recommendations
        risks, recommendations = self._identify_risks_and_recommendations(
            canvas, unit_economics, pricing, projections, scores
        )

        # Compile results
        result = {
            "idea": idea,
            "business_model_validation": {
                "canvas_score": scores["canvas"],
                "unit_economics_score": scores["unit_economics"],
                "pricing_score": scores["pricing"],
                "financial_viability_score": scores["financial"],
                "overall_score": scores["overall"],
            },
            "canvas": {
                block.name: {
                    "content": block.content,
                    "validated": block.validated,
                    "evidence": block.evidence,
                    "gaps": block.gaps,
                    "score": block.score,
                }
                for block in canvas
            },
            "unit_economics": unit_economics,
            "pricing_analysis": pricing,
            "financial_projections": projections,
            "risks": risks,
            "recommendations": recommendations,
            "confidence": min(len(pain_points) * 0.1 + len(market_data.get("sources", [])) * 0.05, 1.0),
            "completed_at": datetime.utcnow().isoformat(),
        }

        # Save findings
        self._save_findings(result)

        return {"output": result}

    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate business model validation output."""
        validation_output = output.get("output", {})
        bm = validation_output.get("business_model_validation", {})

        summary = f"""
        Business Model Validation for: {validation_output.get('idea', 'Unknown')}
        Canvas Score: {bm.get('canvas_score', 0):.1f}/10
        Unit Economics: {bm.get('unit_economics_score', 0):.1f}/10
        Pricing: {bm.get('pricing_score', 0):.1f}/10
        Financial Viability: {bm.get('financial_viability_score', 0):.1f}/10
        Overall: {bm.get('overall_score', 0):.1f}/10
        """

        return await self.audit_output(
            prompt=f"Business model validation for startup idea",
            output=summary,
            task_id=self.task_id
        )

    async def _validate_canvas(
        self,
        idea: str,
        market_data: Dict[str, Any],
        competitors: List[Dict[str, Any]],
        solution_fit: Dict[str, Any],
        pain_points: List[str]
    ) -> List[CanvasBlock]:
        """Validate each Business Model Canvas block."""
        
        prompt = f"""Build and validate a Business Model Canvas for this startup:

Idea: {idea}
Market: {market_data.get('market_maturity', 'unknown')} market, ${market_data.get('tam_usd', 0):,.0f} TAM
Growth: {market_data.get('market_growth_rate', 0):.1%}
Competitors: {len(competitors)} identified
Solution Fit: {solution_fit.get('overall_fit_score', 0):.1f}/10
Pain Points: {', '.join(pain_points[:5])}

For each of the 9 canvas blocks, provide:
1. Content (specific to this business)
2. Validation status (validated/inferred/gap)
3. Evidence supporting this block
4. Gaps/uncertainties
5. Score 1-10

Blocks:
1. Customer Segments - Who are the customers? (be specific)
2. Value Propositions - What unique value for each segment?
3. Channels - How to reach/acquire customers?
4. Customer Relationships - How to retain/grow?
5. Revenue Streams - How make money? (pricing model, tiers)
6. Key Resources - What assets needed? (IP, team, capital, data)
7. Key Activities - What must we do daily?
8. Key Partnerships - Who to partner with?
9. Cost Structure - What are the major costs?

Return ONLY a JSON object with block names as keys, each containing:
{{
  "content": "...",
  "validated": true/false,
  "evidence": ["..."],
  "gaps": ["..."],
  "score": 7
}}"""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    block: {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string"},
                            "validated": {"type": "boolean"},
                            "evidence": {"type": "array", "items": {"type": "string"}},
                            "gaps": {"type": "array", "items": {"type": "string"}},
                            "score": {"type": "number", "minimum": 1, "maximum": 10}
                        }
                    } for block in self.CANVAS_BLOCKS
                }
            }
        )

        canvas = []
        if isinstance(response, dict):
            for block_name in self.CANVAS_BLOCKS:
                block_data = response.get(block_name, {})
                canvas.append(CanvasBlock(
                    name=block_name,
                    content=block_data.get("content", ""),
                    validated=block_data.get("validated", False),
                    evidence=block_data.get("evidence", []),
                    gaps=block_data.get("gaps", []),
                    score=block_data.get("score", 5.0)
                ))
        else:
            # Fallback
            for block_name in self.CANVAS_BLOCKS:
                canvas.append(CanvasBlock(
                    name=block_name,
                    content=f"To be defined for {idea}",
                    validated=False,
                    evidence=[],
                    gaps=["Needs research"],
                    score=3.0
                ))

        return canvas

    async def _calculate_unit_economics(
        self,
        idea: str,
        canvas: List[CanvasBlock],
        market_data: Dict[str, Any],
        competitors: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calculate unit economics using MCP calculator."""
        
        # Extract pricing info from canvas
        revenue_block = next((b for b in canvas if b.name == "revenue_streams"), None)
        cost_block = next((b for b in canvas if b.name == "cost_structure"), None)
        
        # Estimate parameters
        tam = market_data.get("tam_usd", 100_000_000)
        price_per_month = await self._estimate_price(idea, competitors, market_data)
        
        # Use MCP calculator for unit economics
        try:
            ue_result = await self.unit_economics(
                revenue_per_unit=price_per_month * 12,  # Annual
                variable_cost_per_unit=price_per_month * 2,  # Hosting, support per year
                fixed_costs=200_000,  # Team, office, etc. per year
                units_sold=100,  # Year 1 customers
                cac=5000,  # Estimated CAC
                churn_rate=0.05  # 5% monthly
            )
            
            # Also calculate NPV for 3-year projection
            npv_result = await self.npv(
                cash_flows=[ue_result.get("unit_economics", {}).get("net_profit", 0)] * 36,
                rate=0.12,
                initial_investment=500_000
            )
            
            return {
                "unit_economics": ue_result,
                "npv_analysis": npv_result,
                "assumptions": {
                    "price_per_month": price_per_month,
                    "variable_cost_per_month": price_per_month * 2 / 12,
                    "fixed_costs_annual": 200_000,
                    "year_1_customers": 100,
                    "cac": 5000,
                    "monthly_churn": 0.05
                }
            }
        except Exception as e:
            logger.warning(f"MCP calculator failed: {e}")
            return self._fallback_unit_economics(price_per_month)

    def _fallback_unit_economics(self, price: float) -> Dict[str, Any]:
        """Fallback unit economics calculation."""
        annual_revenue = price * 12
        annual_variable = price * 2
        contribution = annual_revenue - annual_variable
        cac = 5000
        ltv = contribution / 0.05  # 5% monthly churn
        payback = cac / (contribution / 12)
        
        return {
            "unit_economics": {
                "revenue_per_unit": annual_revenue,
                "contribution_margin": contribution,
                "contribution_margin_ratio": contribution / annual_revenue if annual_revenue else 0,
                "breakeven": {"units": 200_000 / contribution if contribution > 0 else 0},
                "customer_metrics": {
                    "cac": cac,
                    "ltv": ltv,
                    "ltv_cac_ratio": ltv / cac if cac > 0 else 0,
                    "cac_payback_months": payback
                }
            },
            "assumptions": {
                "price_per_month": price,
                "note": "Fallback calculation - MCP calculator unavailable"
            }
        }

    async def _estimate_price(
        self,
        idea: str,
        competitors: List[Dict[str, Any]],
        market_data: Dict[str, Any]
    ) -> float:
        """Estimate pricing based on competitors and market."""
        if competitors:
            # Try to extract pricing from competitors
            prompt = f"""Estimate monthly price per user for this startup:

Idea: {idea}
Market: {market_data.get('market_maturity', 'unknown')} maturity
Competitors: {json.dumps([{'name': c.get('name', ''), 'model': c.get('business_model', '')} for c in competitors[:5]], indent=2)}

Consider: B2B vs B2C, value delivered, competitor pricing, willingness to pay signals.
Return ONLY a JSON object: {{"price_per_month": 99, "rationale": "..."}}"""

            response = await self.complete_with_structured_output(
                prompt=prompt,
                schema={"type": "object", "properties": {"price_per_month": {"type": "number"}, "rationale": {"type": "string"}}}
            )
            
            if isinstance(response, dict) and "price_per_month" in response:
                return response["price_per_month"]
        
        # Default based on market maturity
        maturity = market_data.get("market_maturity", "growing")
        if maturity == "emerging":
            return 49  # Lower price for new markets
        elif maturity == "growing":
            return 99  # Standard SaaS
        elif maturity == "mature":
            return 149  # Premium for established
        return 79

    async def _validate_pricing(
        self,
        idea: str,
        canvas: List[CanvasBlock],
        unit_economics: Dict[str, Any],
        market_data: Dict[str, Any],
        competitors: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Validate pricing strategy."""
        
        ue = unit_economics.get("unit_economics", {})
        customer_metrics = ue.get("customer_metrics", {})
        
        ltv_cac = customer_metrics.get("ltv_cac_ratio", 0)
        payback = customer_metrics.get("cac_payback_months", 0)
        margin = ue.get("contribution_margin_ratio", 0)
        
        # Pricing health checks
        pricing_health = {
            "ltv_cac_ratio": ltv_cac,
            "ltv_cac_healthy": ltv_cac >= 3,
            "payback_months": payback,
            "payback_healthy": payback <= 12,
            "gross_margin": margin,
            "margin_healthy": margin >= 0.7,
            "score": 0
        }
        
        # Calculate score
        score = 0
        if pricing_health["ltv_cac_healthy"]: score += 3.5
        if pricing_health["payback_healthy"]: score += 3.5
        if pricing_health["margin_healthy"]: score += 3
        
        pricing_health["score"] = score
        
        # Competitive pricing analysis
        if competitors:
            pricing_health["competitive_position"] = await self._analyze_competitive_pricing(idea, competitors)
        
        # Pricing model recommendation
        pricing_health["recommended_model"] = self._recommend_pricing_model(idea, market_data, canvas)
        
        return pricing_health

    async def _analyze_competitive_pricing(
        self,
        idea: str,
        competitors: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Analyze how our pricing compares to competitors."""
        prompt = f"""Analyze competitive pricing landscape for: {idea}

Competitors: {json.dumps([{'name': c.get('name', ''), 'model': c.get('business_model', ''), 'pricing': c.get('pricing', 'unknown')} for c in competitors[:5]], indent=2)}

Identify:
1. Price range in market (low/medium/high)
2. Where a new entrant should position
3. Freemium vs free trial vs paid-only recommendation

Return ONLY JSON:
{{"market_position": "budget|mid-market|premium", "recommendation": "..."}}"""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={"type": "object", "properties": {"market_position": {"type": "string"}, "recommendation": {"type": "string"}}}
        )
        
        if isinstance(response, dict):
            return response
        return {"market_position": "mid-market", "recommendation": "Start with freemium to build user base"}

    def _recommend_pricing_model(
        self,
        idea: str,
        market_data: Dict[str, Any],
        canvas: List[CanvasBlock]
    ) -> Dict[str, Any]:
        """Recommend pricing model structure."""
        maturity = market_data.get("market_maturity", "growing")
        
        if maturity == "emerging":
            return {
                "model": "freemium",
                "tiers": ["Free (limited)", "Pro $29/mo", "Team $79/mo"],
                "rationale": "Low friction adoption in new market"
            }
        elif maturity == "growing":
            return {
                "model": "tiered subscription",
                "tiers": ["Starter $49/mo", "Professional $149/mo", "Enterprise $499/mo"],
                "rationale": "Standard SaaS model for growing markets"
            }
        else:
            return {
                "model": "value-based / enterprise",
                "tiers": ["Professional $199/mo", "Business $499/mo", "Enterprise custom"],
                "rationale": "Mature market requires differentiation on value"
            }

    async def _create_financial_projections(
        self,
        idea: str,
        canvas: List[CanvasBlock],
        unit_economics: Dict[str, Any],
        pricing: Dict[str, Any],
        market_data: Dict[str, Any],
        depth: str
    ) -> Dict[str, Any]:
        """Create financial projections using MCP calculator."""
        
        ue = unit_economics.get("unit_economics", {})
        assumptions = unit_economics.get("assumptions", {})
        
        months = 36 if depth == "thorough" else 24 if depth == "standard" else 12
        
        try:
            # Starting revenue from unit economics
            price = assumptions.get("price_per_month", 99)
            starting_customers = 10
            starting_revenue = starting_customers * price
            
            # Growth rate from market
            growth_rate = market_data.get("market_growth_rate", 0.15) / 12  # Monthly
            
            model = await self.financial_model(
                revenue=starting_revenue,
                revenue_growth_rate=min(growth_rate * 2, 0.3),  # Startup grows faster than market
                gross_margin=ue.get("contribution_margin_ratio", 0.75),
                operating_expenses=assumptions.get("fixed_costs_annual", 200_000) / 12,
                opex_growth_rate=0.05,
                months=months,
                tax_rate=0.21
            )
            
            # Calculate key milestones
            projections = model.get("projections", [])
            profitable_month = next((p["month"] for p in projections if p["net_income"] > 0), None)
            breakeven_month = next((p["month"] for p in projections if p["cumulative_profit"] > 0), None)
            
            return {
                "projections": projections,
                "summary": model.get("summary", {}),
                "assumptions": model.get("assumptions", {}),
                "milestones": {
                    "first_profitable_month": profitable_month,
                    "breakeven_month": breakeven_month,
                    "month_12_revenue": projections[11]["revenue"] if len(projections) > 11 else 0,
                    "month_12_profit": projections[11]["net_income"] if len(projections) > 11 else 0,
                    "month_24_revenue": projections[23]["revenue"] if len(projections) > 23 else 0,
                    "month_36_revenue": projections[35]["revenue"] if len(projections) > 35 else 0,
                },
                "funding_needs": {
                    "pre_seed": max(0, -min(p["cumulative_profit"] for p in projections[:12])) if projections else 100_000,
                    "seed": max(0, -min(p["cumulative_profit"] for p in projections[:24])) if len(projections) > 12 else 500_000,
                    "series_a": max(0, -min(p["cumulative_profit"] for p in projections)) if len(projections) > 24 else 1_500_000,
                }
            }
        except Exception as e:
            logger.warning(f"Financial model failed: {e}")
            return self._fallback_projections(months)

    def _fallback_projections(self, months: int) -> Dict[str, Any]:
        """Fallback financial projections."""
        return {
            "projections": [],
            "summary": {"total_revenue": 0, "total_profit": 0},
            "milestones": {"first_profitable_month": 18, "breakeven_month": 30},
            "funding_needs": {"pre_seed": 100_000, "seed": 500_000, "series_a": 1_500_000},
            "note": "Fallback - MCP calculator unavailable"
        }

    def _calculate_scores(
        self,
        canvas: List[CanvasBlock],
        unit_economics: Dict[str, Any],
        pricing: Dict[str, Any],
        projections: Dict[str, Any]
    ) -> Dict[str, float]:
        """Calculate overall validation scores."""
        
        # Canvas score - average of block scores
        canvas_scores = [b.score for b in canvas if b.score > 0]
        canvas_score = sum(canvas_scores) / len(canvas_scores) if canvas_scores else 0
        
        # Unit economics score
        ue = unit_economics.get("unit_economics", {})
        cm = ue.get("customer_metrics", {})
        ltv_cac = cm.get("ltv_cac_ratio", 0)
        payback = cm.get("cac_payback_months", 100)
        margin = ue.get("contribution_margin_ratio", 0)
        
        ue_score = 0
        if ltv_cac >= 3: ue_score += 4
        elif ltv_cac >= 1.5: ue_score += 2
        if payback <= 12: ue_score += 3
        elif payback <= 18: ue_score += 1.5
        if margin >= 0.7: ue_score += 3
        elif margin >= 0.5: ue_score += 1.5
        
        # Pricing score
        pricing_score = pricing.get("score", 0)
        
        # Financial viability score
        milestones = projections.get("milestones", {})
        fin_score = 0
        if milestones.get("first_profitable_month") and milestones["first_profitable_month"] <= 18:
            fin_score += 3
        if milestones.get("breakeven_month") and milestones["breakeven_month"] <= 36:
            fin_score += 4
        if milestones.get("month_24_revenue", 0) > 1_000_000:
            fin_score += 3
        
        overall = (canvas_score + ue_score + pricing_score + fin_score) / 4
        
        return {
            "canvas": canvas_score,
            "unit_economics": ue_score,
            "pricing": pricing_score,
            "financial": fin_score,
            "overall": overall
        }

    def _identify_risks_and_recommendations(
        self,
        canvas: List[CanvasBlock],
        unit_economics: Dict[str, Any],
        pricing: Dict[str, Any],
        projections: Dict[str, Any],
        scores: Dict[str, float]
    ) -> tuple[List[str], List[str]]:
        """Identify risks and recommendations."""
        risks = []
        recommendations = []
        
        # Canvas risks
        low_blocks = [b for b in canvas if b.score < 5]
        for b in low_blocks:
            risks.append(f"Canvas block '{b.name}' has low validation (score: {b.score:.1f})")
            recommendations.append(f"Validate {b.name} with customer interviews and market data")
        
        # Unit economics risks
        ue = unit_economics.get("unit_economics", {})
        cm = ue.get("customer_metrics", {})
        if cm.get("ltv_cac_ratio", 0) < 3:
            risks.append(f"LTV:CAC ratio is {cm.get('ltv_cac_ratio', 0):.1f} (target: 3+)")
            recommendations.append("Reduce CAC or increase LTV via pricing/retention improvements")
        if cm.get("cac_payback_months", 100) > 12:
            risks.append(f"CAC payback is {cm.get('cac_payback_months', 0):.1f} months (target: <12)")
            recommendations.append("Optimize acquisition channels or increase pricing")
        if ue.get("contribution_margin_ratio", 0) < 0.7:
            risks.append(f"Gross margin is {ue.get('contribution_margin_ratio', 0):.0%} (target: 70%+)")
            recommendations.append("Reduce variable costs or increase pricing")
        
        # Financial risks
        milestones = projections.get("milestones", {})
        if not milestones.get("first_profitable_month") or milestones.get("first_profitable_month", 100) > 24:
            risks.append("Profitability not achieved within 24 months")
            recommendations.append("Accelerate revenue growth or reduce burn rate")
        
        funding = projections.get("funding_needs", {})
        if funding.get("seed", 0) > 1_000_000:
            risks.append(f"High seed funding requirement: ${funding.get('seed', 0):,.0f}")
            recommendations.append("Validate willingness to pay earlier; consider smaller initial scope")
        
        # Overall score-based recommendations
        if scores["overall"] < 5:
            risks.append(f"Overall business model score is low: {scores['overall']:.1f}/10")
            recommendations.append("Fundamental business model review needed before proceeding")
        
        return risks, recommendations

    def _save_findings(self, result: Dict[str, Any]) -> None:
        """Save key findings to knowledge base."""
        if not self._session_id or not self._agent_id:
            return

        bm = result.get("business_model_validation", {})

        self.save_research_finding(
            finding=f"Business Model: Canvas {bm.get('canvas_score', 0):.1f}/10, "
                    f"Unit Econ {bm.get('unit_economics_score', 0):.1f}/10, "
                    f"Pricing {bm.get('pricing_score', 0):.1f}/10, "
                    f"Financial {bm.get('financial_viability_score', 0):.1f}/10",
            source="business_model_validator",
            topic="business_model",
            confidence=result.get("confidence", 0.5),
            metadata={"overall_score": bm.get("overall_score", 0)}
        )

        for risk in result.get("risks", [])[:5]:
            self.save_research_finding(
                finding=f"Risk: {risk}",
                source="business_model_validator",
                topic="business_risks",
                confidence=0.8
            )


def create_business_model_validator_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
) -> BusinessModelValidatorAgent:
    """Create a configured business model validator agent."""
    config = AgentConfig(
        role=AgentRole.ANALYST,
        name="business_model_validator",
        system_prompt="""You are a Business Model Validator Agent specializing in startup business model validation.
Your role is to validate the Business Model Canvas, calculate unit economics, validate pricing,
and create financial projections to assess financial viability.

Key responsibilities:
1. Validate all 9 Business Model Canvas blocks with evidence
2. Calculate unit economics: CAC, LTV, payback period, contribution margin
3. Validate pricing strategy against competitors and unit economics
4. Create financial projections (revenue, profit, cash flow, funding needs)
5. Identify financial risks and provide actionable recommendations

Methodology:
- Use validated pain points and market data as inputs
- Apply financial calculator (MCP) for rigorous calculations
- Benchmark unit economics against SaaS/startup benchmarks:
  * LTV:CAC >= 3
  * CAC Payback <= 12 months
  * Gross Margin >= 70%
  * Net Revenue Retention >= 100%
- Model multiple scenarios (base, optimistic, conservative)

Red flags:
- LTV:CAC < 3 (unsustainable acquisition)
- Payback > 18 months (cash flow risk)
- Gross margin < 50% (not software economics)
- No path to profitability within 36 months
- Single revenue stream dependency
- Cost structure doesn't scale with revenue

Output: Structured validation with scores, unit economics, projections, and risks.""",
        task_type=TaskType.COMPLEX,
        temperature=0.3,
    )

    return BusinessModelValidatorAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client
    )