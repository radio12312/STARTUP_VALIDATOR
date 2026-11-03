"""Report Generator Agent - Generates comprehensive validation reports and executive summaries.

Compiles all agent outputs into structured reports for different audiences
(internal, investors, team) with multiple format options.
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
class ReportSection:
    """A section of the validation report."""
    title: str
    content: str
    data: Dict[str, Any] = field(default_factory=dict)
    charts: List[Dict[str, Any]] = field(default_factory=list)
    priority: int = 0  # For ordering


@dataclass
class ValidationReport:
    """Complete validation report."""
    executive_summary: str = ""
    sections: List[ReportSection] = field(default_factory=list)
    decision: str = "PENDING"  # GO, CONDITIONAL, NO_GO
    confidence: float = 0.0
    key_metrics: Dict[str, Any] = field(default_factory=dict)
    risks: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    appendices: Dict[str, Any] = field(default_factory=dict)


class ReportGeneratorAgent(BaseAgent):
    """Agent for generating validation reports and presentations."""

    REPORT_TEMPLATES = {
        "internal": {
            "sections": [
                "executive_summary",
                "validation_overview",
                "market_analysis",
                "pain_point_validation",
                "solution_fit",
                "business_model",
                "gtm_strategy",
                "risk_assessment",
                "recommendations",
                "appendix_data"
            ],
            "detail_level": "high",
            "include_raw_data": True
        },
        "investors": {
            "sections": [
                "executive_summary",
                "problem_solution",
                "market_opportunity",
                "business_model",
                "traction_validation",
                "gtm_strategy",
                "financial_projections",
                "team_and_risks",
                "investment_ask"
            ],
            "detail_level": "medium",
            "include_raw_data": False
        },
        "team": {
            "sections": [
                "executive_summary",
                "key_findings",
                "action_items",
                "product_priorities",
                "gtm_priorities",
                "metrics_to_track",
                "risks_and_mitigations"
            ],
            "detail_level": "medium",
            "include_raw_data": False
        }
    }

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
        """Generate validation report."""
        idea = context.input_data.get("idea", "")
        depth = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        audience = context.input_data.get("audience", "internal")
        format_type = context.input_data.get("format", "markdown")
        
        # Get all agent results from context
        agent_results = context.input_data.get("agent_results", {})
        
        logger.info(f"Generating {audience} report for: {idea}")

        # 1. Determine decision and confidence
        decision, confidence = self._make_decision(agent_results)

        # 2. Build report sections based on audience
        template = self.REPORT_TEMPLATES.get(audience, self.REPORT_TEMPLATES["internal"])
        sections = await self._build_sections(agent_results, template, idea, depth)

        # 3. Generate executive summary
        executive_summary = await self._generate_executive_summary(
            idea, agent_results, decision, confidence, audience
        )

        # 4. Extract key metrics
        key_metrics = self._extract_key_metrics(agent_results)

        # 5. Compile risks and recommendations
        risks = self._compile_risks(agent_results)
        recommendations = self._compile_recommendations(agent_results)

        # 6. Create appendices
        appendices = self._create_appendices(agent_results, template)

        # Build report
        report = ValidationReport(
            executive_summary=executive_summary,
            sections=sections,
            decision=decision,
            confidence=confidence,
            key_metrics=key_metrics,
            risks=risks,
            recommendations=recommendations,
            appendices=appendices
        )

        # 7. Render in requested format
        rendered = self._render_report(report, format_type, audience)

        # 8. Save artifacts
        artifacts = await self._save_artifacts(report, rendered, format_type, audience)

        result = {
            "idea": idea,
            "audience": audience,
            "format": format_type,
            "report": {
                "executive_summary": report.executive_summary,
                "decision": report.decision,
                "confidence": report.confidence,
                "key_metrics": report.key_metrics,
                "risks": report.risks,
                "recommendations": report.recommendations,
                "sections": [
                    {
                        "title": s.title,
                        "content": s.content,
                        "data": s.data,
                        "charts": s.charts
                    }
                    for s in report.sections
                ],
                "appendices": report.appendices
            },
            "rendered_output": rendered,
            "artifacts": artifacts,
            "completed_at": datetime.utcnow().isoformat(),
        }

        # Save findings
        self._save_findings(result)

        return {"output": result}

    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate report output."""
        report_output = output.get("output", {})
        report = report_output.get("report", {})

        summary = f"""
        Report Generated for: {report_output.get('idea', 'Unknown')}
        Audience: {report_output.get('audience', 'internal')}
        Format: {report_output.get('format', 'markdown')}
        Decision: {report.get('decision', 'PENDING')}
        Confidence: {report.get('confidence', 0):.1%}
        Sections: {len(report.get('sections', []))}
        Key Metrics: {len(report.get('key_metrics', {}))}
        """

        return await self.audit_output(
            prompt=f"Validation report generation for startup idea",
            output=summary,
            task_id=self.task_id
        )

    def _make_decision(
        self,
        agent_results: Dict[str, Any]
    ) -> tuple[str, float]:
        """Make Go/Conditional/No-Go decision from agent results."""
        
        # Extract scores from each agent
        scores = {}
        
        # Market Research
        mr = agent_results.get("market_research", {}).get("output", {})
        if mr:
            market_data = mr.get("market_data", {})
            tam = market_data.get("tam_usd", 0)
            growth = market_data.get("market_growth_rate", 0)
            scores["market"] = min(10, (tam / 100_000_000) * 3 + growth * 20 + 2)
        
        # Pain Point Validation
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        if pp:
            pain_score = pp.get("pain_score", 0)
            wtp = pp.get("wtp_signals", 0)
            evidence = pp.get("evidence_count", 0)
            scores["pain"] = min(10, pain_score + wtp * 0.5 + evidence * 0.2)
        
        # Solution Fit
        sf = agent_results.get("solution_fit", {}).get("output", {})
        if sf:
            fit = sf.get("solution_fit_analysis", {})
            scores["solution"] = fit.get("overall_fit_score", 0)
        
        # Business Model
        bm = agent_results.get("business_model", {}).get("output", {})
        if bm:
            bmv = bm.get("business_model_validation", {})
            scores["business"] = bmv.get("overall_score", 0)
        
        # GTM Strategy
        gtm = agent_results.get("gtm_strategy", {}).get("output", {})
        if gtm:
            gtm_strat = gtm.get("gtm_strategy", {})
            acquisition = gtm_strat.get("acquisition_model", {})
            ltv_cac = acquisition.get("ltv_cac_ratio", 0)
            payback = acquisition.get("payback_months", 100)
            scores["gtm"] = min(10, (ltv_cac * 2 if ltv_cac > 0 else 0) + (12 - payback) * 0.5 + 3)
        
        # Calculate weighted average
        weights = {"market": 0.2, "pain": 0.25, "solution": 0.2, "business": 0.2, "gtm": 0.15}
        available_weights = {k: v for k, v in weights.items() if k in scores}
        total_weight = sum(available_weights.values())
        
        if total_weight > 0:
            weighted_score = sum(scores[k] * available_weights[k] for k in available_weights) / total_weight
        else:
            weighted_score = 5.0
        
        # Decision thresholds
        if weighted_score >= 7.0:
            decision = "GO"
        elif weighted_score >= 4.5:
            decision = "CONDITIONAL"
        else:
            decision = "NO_GO"
        
        confidence = min(weighted_score / 10, 1.0)
        
        return decision, confidence

    async def _build_sections(
        self,
        agent_results: Dict[str, Any],
        template: Dict[str, Any],
        idea: str,
        depth: str
    ) -> List[ReportSection]:
        """Build report sections from agent results."""
        
        sections = []
        section_map = {
            "executive_summary": self._section_executive_summary,
            "validation_overview": self._section_validation_overview,
            "market_analysis": self._section_market_analysis,
            "pain_point_validation": self._section_pain_point_validation,
            "solution_fit": self._section_solution_fit,
            "business_model": self._section_business_model,
            "gtm_strategy": self._section_gtm_strategy,
            "risk_assessment": self._section_risk_assessment,
            "recommendations": self._section_recommendations,
            "appendix_data": self._section_appendix_data,
            # Investor-specific
            "problem_solution": self._section_problem_solution,
            "market_opportunity": self._section_market_opportunity,
            "traction_validation": self._section_traction_validation,
            "financial_projections": self._section_financial_projections,
            "team_and_risks": self._section_team_and_risks,
            "investment_ask": self._section_investment_ask,
            # Team-specific
            "key_findings": self._section_key_findings,
            "action_items": self._section_action_items,
            "product_priorities": self._section_product_priorities,
            "gtm_priorities": self._section_gtm_priorities,
            "metrics_to_track": self._section_metrics_to_track,
            "risks_and_mitigations": self._section_risks_and_mitigations,
        }
        
        for i, section_name in enumerate(template["sections"]):
            if section_name in section_map:
                try:
                    section = await section_map[section_name](agent_results, idea, depth)
                    section.priority = i
                    sections.append(section)
                except Exception as e:
                    logger.warning(f"Failed to build section {section_name}: {e}")
        
        return sections

    # ==================== Section Builders ====================
    
    async def _section_executive_summary(self, agent_results, idea, depth) -> ReportSection:
        return ReportSection(
            title="Executive Summary",
            content="",  # Filled separately
            data={}
        )

    async def _section_validation_overview(self, agent_results, idea, depth) -> ReportSection:
        completed = [k for k, v in agent_results.items() if v.get("output")]
        failed = [k for k, v in agent_results.items() if not v.get("output") and k != "report_generator"]
        
        content = f"""## Validation Overview

**Idea:** {idea}
**Depth:** {depth.upper()}
**Agents Run:** {len(completed)} completed, {len(failed)} failed

### Completed Stages:
{chr(10).join(f'- ✅ {s.replace("_", " ").title()}' for s in completed)}

### Failed/Skipped Stages:
{chr(10).join(f'- ❌ {s.replace("_", " ").title()}' for s in failed) if failed else 'None'}

### Validation Flow:
Market Research → Pain Point Validation → Solution Fit → Business Model → GTM Strategy → Report
"""
        return ReportSection(title="Validation Overview", content=content, data={"completed": completed, "failed": failed})

    async def _section_market_analysis(self, agent_results, idea, depth) -> ReportSection:
        mr = agent_results.get("market_research", {}).get("output", {})
        if not mr:
            return ReportSection(title="Market Analysis", content="*Market research not completed*", data={})
        
        market_data = mr.get("market_data", {})
        competitors = mr.get("competitors", [])
        trends = mr.get("top_trends", [])
        
        content = f"""## Market Analysis

### Market Sizing
- **TAM (Total Addressable Market):** ${market_data.get('tam_usd', 0):,.0f}
- **SAM (Serviceable Addressable Market):** ${market_data.get('sam_usd', 0):,.0f}
- **SOM (Serviceable Obtainable Market):** ${market_data.get('som_usd', 0):,.0f}
- **Market Growth Rate:** {market_data.get('market_growth_rate', 0):.1%}
- **Market Maturity:** {market_data.get('market_maturity', 'Unknown').title()}
- **Geographic Scope:** {market_data.get('geographic_scope', 'Global')}

### Key Trends
{chr(10).join(f'- {t}' for t in trends[:7]) if trends else 'No trends identified'}

### Competitive Landscape
**Competitors Identified:** {len(competitors)}

{chr(10).join(f'- **{c.get("name", "Unknown")}** - {c.get("description", "No description")[:100]} (Threat: {c.get("threat_level", "medium")})' for c in competitors[:8]) if competitors else 'No competitors analyzed'}

### Market Dynamics
{json.dumps(mr.get("market_dynamics", {}), indent=2) if mr.get("market_dynamics") else "Not analyzed"}

### Methodology
{mr.get("methodology", "Standard market research methodology applied")}

### Confidence
{mr.get("confidence", 0):.0%} ({len(mr.get("sources", []))} sources)
"""
        return ReportSection(
            title="Market Analysis",
            content=content,
            data={"market_data": market_data, "competitors": competitors, "trends": trends}
        )

    async def _section_pain_point_validation(self, agent_results, idea, depth) -> ReportSection:
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        if not pp:
            return ReportSection(title="Pain Point Validation", content="*Pain point validation not completed*", data={})
        
        evidence = pp.get("evidence", [])
        interviews = pp.get("interviews", [])
        
        content = f"""## Pain Point Validation

### Summary Scores
- **Pain Score:** {pp.get('pain_score', 0):.1f}/10
- **WTP Signals:** {pp.get('wtp_signals', 0)}
- **Evidence Count:** {pp.get('evidence_count', 0)}
- **Interviews Simulated:** {len(interviews)}

### Top Pain Points
{chr(10).join(f'- {p}' for p in pp.get('top_pain_points', [])[:5]) if pp.get('top_pain_points') else 'None identified'}

### Severity Distribution
{json.dumps(pp.get('severity_distribution', {}), indent=2)}

### Source Distribution
{json.dumps(pp.get('source_distribution', {}), indent=2)}

### Evidence Samples (Top 5)
{chr(10).join(f'**{e.get("source", "").title()}** (Relevance: {e.get("relevance_score", 0):.2f}): {e.get("excerpt", "")[:200]}...' for e in evidence[:5]) if evidence else 'No evidence collected'}

### Simulated Interviews
{chr(10).join(f'**{i.get("persona", "")}** - Urgency: {i.get("urgency", "")}, Price Sensitivity: {i.get("price_sensitivity", "")}, WTP: {i.get("willingness_to_pay", "N/A")}' for i in interviews[:5]) if interviews else 'No interviews simulated'}

### Confidence
{pp.get('confidence', 0):.0%}
"""
        return ReportSection(
            title="Pain Point Validation",
            content=content,
            data={"pain_score": pp.get('pain_score', 0), "wtp_signals": pp.get('wtp_signals', 0), "evidence": evidence}
        )

    async def _section_solution_fit(self, agent_results, idea, depth) -> ReportSection:
        sf = agent_results.get("solution_fit", {}).get("output", {})
        if not sf:
            return ReportSection(title="Solution Fit Analysis", content="*Solution fit analysis not completed*", data={})
        
        fit = sf.get("solution_fit_analysis", {})
        features = sf.get("features", [])
        roadmap = sf.get("roadmap", {})
        
        content = f"""## Solution Fit Analysis

### Fit Scores
- **Problem-Solution Fit:** {fit.get('problem_solution_fit_score', 0):.1f}/10
- **Differentiation:** {fit.get('differentiation_score', 0):.1f}/10
- **Feasibility:** {fit.get('feasibility_score', 0):.1f}/10
- **Overall Fit:** {fit.get('overall_fit_score', 0):.1f}/10

### Implementation Profile
- **Complexity:** {sf.get('implementation_complexity', 'Unknown').title()}
- **Time to MVP:** {sf.get('time_to_mvp_months', 0)} months
- **Required Skills:** {', '.join(sf.get('required_team_skills', []))}
- **Key Dependencies:** {', '.join(sf.get('dependencies', [])[:5])}

### Unique Differentiators
{chr(10).join(f'- {d}' for d in sf.get('unique_differentiators', [])[:5]) if sf.get('unique_differentiators') else 'None identified'}

### Competitive Advantages
{chr(10).join(f'- {a}' for a in sf.get('competitive_advantages', [])[:5]) if sf.get('competitive_advantages') else 'None identified'}

### Technical Risks
{chr(10).join(f'- ⚠️ {r}' for r in sf.get('technical_risks', [])[:5]) if sf.get('technical_risks') else 'None identified'}

### Feature Priorities (Top 8)
| Feature | Impact | Effort | Diff. Potential | Risk | Priority |
|---------|--------|--------|-----------------|------|----------|
{chr(10).join(f'| {f.get("name", "")} | {f.get("impact_score", 0)}/10 | {f.get("effort_score", 0)}/10 | {f.get("differentiation_potential", 0)}/10 | {f.get("technical_risk", 0)}/10 | {f.get("priority", "").title()} |' for f in features[:8]) if features else '| No features analyzed | | | | | |'}

### Implementation Roadmap
**MVP ({roadmap.get("mvp", {}).get("timeline_months", 0)} months):** {', '.join(roadmap.get("mvp", {}).get("features", [])[:5])}
**V1 (+3 months):** {', '.join(roadmap.get("v1", {}).get("features", [])[:5])}
**V2+ (+9 months):** {', '.join(roadmap.get("v2_plus", {}).get("features", [])[:5])}

### Milestones
{chr(10).join(f'- **Month {m.get("month", 0)}:** {m.get("milestone", "")}' for m in roadmap.get("milestones", []) if m.get("milestone"))}

### Confidence
{sf.get('confidence', 0):.0%}
"""
        return ReportSection(
            title="Solution Fit Analysis",
            content=content,
            data={"fit_scores": fit, "features": features, "roadmap": roadmap}
        )

    async def _section_business_model(self, agent_results, idea, depth) -> ReportSection:
        bm = agent_results.get("business_model", {}).get("output", {})
        if not bm:
            return ReportSection(title="Business Model Validation", content="*Business model validation not completed*", data={})
        
        bmv = bm.get("business_model_validation", {})
        canvas = bm.get("canvas", {})
        ue = bm.get("unit_economics", {})
        pricing = bm.get("pricing_analysis", {})
        projections = bm.get("financial_projections", {})
        
        content = f"""## Business Model Validation

### Validation Scores
- **Canvas:** {bmv.get('canvas_score', 0):.1f}/10
- **Unit Economics:** {bmv.get('unit_economics_score', 0):.1f}/10
- **Pricing:** {bmv.get('pricing_score', 0):.1f}/10
- **Financial Viability:** {bmv.get('financial_viability_score', 0):.1f}/10
- **Overall:** {bmv.get('overall_score', 0):.1f}/10

### Business Model Canvas
{chr(10).join(f'**{k.replace("_", " ").title()}:** {v.get("content", "Not defined")[:200]}' + (f' [Score: {v.get("score", 0):.1f}/10]' if v.get("score") else '') for k, v in canvas.items())}

### Unit Economics
"""
        ue_data = ue.get("unit_economics", {})
        if ue_data:
            ue_metrics = ue_data.get("unit_economics", {})
            cust_metrics = ue_metrics.get("customer_metrics", {})
            content += f"""- **Revenue per Unit (Annual):** ${ue_metrics.get('revenue_per_unit', 0):,.0f}
- **Contribution Margin:** ${ue_metrics.get('contribution_margin', 0):,.0f} ({ue_metrics.get('contribution_margin_ratio', 0):.0%})
- **Breakeven Units:** {ue_metrics.get('breakeven', {}).get('units', 0):,.0f}
- **CAC:** ${cust_metrics.get('cac', 0):,.0f}
- **LTV:** ${cust_metrics.get('ltv', 0):,.0f}
- **LTV:CAC Ratio:** {cust_metrics.get('ltv_cac_ratio', 0):.1f}x {'✅' if cust_metrics.get('ltv_cac_ratio', 0) >= 3 else '❌'}
- **CAC Payback:** {cust_metrics.get('cac_payback_months', 0):.1f} months {'✅' if cust_metrics.get('cac_payback_months', 0) <= 12 else '❌'}
"""
        
        content += f"""
### Pricing Analysis
- **Model:** {pricing.get('recommended_model', {}).get('model', 'Not determined')}
- **Tiers:** {', '.join(pricing.get('recommended_model', {}).get('tiers', ['Not defined']))}
- **LTV:CAC Healthy:** {'✅' if pricing.get('ltv_cac_healthy') else '❌'} ({pricing.get('ltv_cac_ratio', 0):.1f}x)
- **Payback Healthy:** {'✅' if pricing.get('payback_healthy') else '❌'} ({pricing.get('payback_months', 0):.1f} months)
- **Margin Healthy:** {'✅' if pricing.get('margin_healthy') else '❌'} ({pricing.get('gross_margin', 0):.0%})
- **Competitive Position:** {pricing.get('competitive_position', {}).get('market_position', 'Not analyzed')}

### Financial Projections (Month 12/24/36)
"""
        milestones = projections.get("milestones", {})
        content += f"""- **Month 12 Revenue:** ${milestones.get('month_12_revenue', 0):,.0f}
- **Month 24 Revenue:** ${milestones.get('month_24_revenue', 0):,.0f}
- **Month 36 Revenue:** ${milestones.get('month_36_revenue', 0):,.0f}
- **First Profitable Month:** {milestones.get('first_profitable_month', 'N/A')}
- **Breakeven Month:** {milestones.get('breakeven_month', 'N/A')}

### Funding Requirements
"""
        funding = projections.get("funding_needs", {})
        content += f"""- **Pre-Seed:** ${funding.get('pre_seed', 0):,.0f}
- **Seed:** ${funding.get('seed', 0):,.0f}
- **Series A:** ${funding.get('series_a', 0):,.0f}

### Risks
{chr(10).join(f'- ⚠️ {r}' for r in bm.get('risks', [])[:8]) if bm.get('risks') else 'None identified'}

### Recommendations
{chr(10).join(f'- 💡 {r}' for r in bm.get('recommendations', [])[:8]) if bm.get('recommendations') else 'None'}

### Confidence
{bm.get('confidence', 0):.0%}
"""
        return ReportSection(
            title="Business Model Validation",
            content=content,
            data={"scores": bmv, "unit_economics": ue, "pricing": pricing, "projections": projections}
        )

    async def _section_gtm_strategy(self, agent_results, idea, depth) -> ReportSection:
        gtm = agent_results.get("gtm_strategy", {}).get("output", {})
        if not gtm:
            return ReportSection(title="GTM Strategy", content="*GTM strategy not completed*", data={})
        
        strategy = gtm.get("gtm_strategy", {})
        positioning = strategy.get("positioning", {})
        channels = strategy.get("channel_strategy", {})
        acquisition = strategy.get("acquisition_model", {})
        launch = strategy.get("launch_plan", {})
        metrics = strategy.get("metrics_dashboard", {})
        budget = strategy.get("budget_allocation", {})
        timeline = strategy.get("timeline", {})
        
        content = f"""## Go-to-Market Strategy

### Positioning
**Statement:** {positioning.get('statement', 'Not defined')}

**Tagline:** {positioning.get('tagline', 'Not defined')}

**Value Propositions:**
{chr(10).join(f'- **{vp.get("pillar", "")}:** {vp.get("description", "")} (Proof: {vp.get("proof", "N/A")})' for vp in positioning.get('value_propositions', [])[:3])}

### Channel Strategy
**High-Priority Channels:** {', '.join(channels.get('recommended_channels', []))}

**Channel Details:**
{chr(10).join(f'- **{c.get("channel", "")}:** CAC ${c.get("cac", 0):,.0f}, Conv: {c.get("conversion_rate", 0):.1%}, Time: {c.get("time_to_result", "")}, Priority: {c.get("priority", "").title()} - {c.get("rationale", "")[:100]}' for c in channels.get('channel_details', [])[:6])}

### Acquisition Model
- **Blended CAC:** ${acquisition.get('blended_cac', 0):,.0f}
- **Monthly Customer Capacity:** {acquisition.get('monthly_customer_capacity', 0)}
- **Avg Annual Value:** ${acquisition.get('avg_annual_value', 0):,.0f}
- **Payback Period:** {acquisition.get('payback_months', 0):.1f} months
- **LTV:CAC Ratio:** {acquisition.get('ltv_cac_ratio', 0):.1f}x
- **Channel Mix:** {', '.join(acquisition.get('channel_mix', {}).get('high_priority', []))}

### Launch Plan ({len(launch.get('phases', []))} Phases)
{chr(10).join(f'**Phase: {p.get("phase", "")}** ({p.get("duration_weeks", 0)} weeks) - Budget: {p.get("budget_pct", 0)}%{chr(10)}  Objectives: {", ".join(p.get("objectives", []))}{chr(10)}  Key Metrics: {", ".join(p.get("metrics", []))}' for p in launch.get('phases', [])[:3])}

### Metrics Dashboard
**Leading Indicators:** {', '.join(metrics.get('leading_indicators', [])[:5])}
**Lagging Indicators:** {', '.join(metrics.get('lagging_indicators', [])[:5])}
**Board Metrics:** {', '.join(metrics.get('board_metrics', []))}

### Budget Allocation
- **Total GTM Budget:** ${budget.get('total_gtm_budget', 0):,.0f}
- **First 90 Days:** ${budget.get('first_90_days', 0):,.0f}
- **By Phase:** Foundation: ${budget.get('by_phase', {}).get('foundation', 0):,.0f}, Launch: ${budget.get('by_phase', {}).get('launch', 0):,.0f}, Scale: ${budget.get('by_phase', {}).get('scale', 0):,.0f}
- **By Channel:** {', '.join(f'{k}: ${v:,.0f}' for k, v in budget.get('by_channel', {}).items())}

### Timeline
**Total Duration:** {timeline.get('total_weeks', 0)} weeks
{chr(10).join(f'- **Week {m.get("week", 0)}:** {m.get("milestone", "")}' for m in timeline.get('milestones', [])[:4])}

### Risks
{chr(10).join(f'- ⚠️ {r}' for r in strategy.get('risks', [])[:8]) if strategy.get('risks') else 'None identified'}

### Confidence
{gtm.get('confidence', 0):.0%}
"""
        return ReportSection(
            title="GTM Strategy",
            content=content,
            data={"positioning": positioning, "channels": channels, "acquisition": acquisition}
        )

    async def _section_risk_assessment(self, agent_results, idea, depth) -> ReportSection:
        all_risks = []
        
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            risks = output.get("gtm_strategy", {}).get("risks", []) or output.get("risks", [])
            for r in risks:
                all_risks.append(f"[{agent_name.replace('_', ' ').title()}] {r}")
        
        # Categorize
        categories = {
            "Market": [r for r in all_risks if any(k in r.lower() for k in ["market", "tam", "competitor", "growth"])],
            "Product": [r for r in all_risks if any(k in r.lower() for k in ["technical", "feature", "feasibility", "implementation", "complexity"])],
            "Business": [r for r in all_risks if any(k in r.lower() for k in ["unit economic", "ltv", "cac", "payback", "margin", "funding", "pricing"])],
            "GTM": [r for r in all_risks if any(k in r.lower() for k in ["channel", "cac", "acquisition", "launch", "positioning", "budget"])],
            "Other": [r for r in all_risks if not any(k in r.lower() for k in ["market", "tam", "competitor", "growth", "technical", "feature", "feasibility", "implementation", "complexity", "unit economic", "ltv", "cac", "payback", "margin", "funding", "pricing", "channel", "acquisition", "launch", "positioning", "budget"])]
        }
        
        content = f"""## Risk Assessment

**Total Risks Identified:** {len(all_risks)}

{chr(10).join(f'### {cat} Risks ({len(risks)}){chr(10)}{chr(10).join(f"- {r}" for r in risks[:5])}{chr(10)}' for cat, risks in categories.items() if risks)}

### Risk Matrix
| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Market size overestimated | Medium | High | Validate with bottom-up analysis |
| CAC higher than modeled | High | High | Diversify channels, test early |
| Technical complexity underestimated | Medium | High | Spike risky components early |
| Competitive response | Medium | Medium | Build moats, move fast |
| Team scaling challenges | Medium | Medium | Hire ahead of need |
"""
        return ReportSection(title="Risk Assessment", content=content, data={"risks": all_risks, "categories": categories})

    async def _section_recommendations(self, agent_results, idea, depth) -> ReportSection:
        all_recs = []
        
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            recs = output.get("recommendations", [])
            for r in recs:
                all_recs.append(f"[{agent_name.replace('_', ' ').title()}] {r}")
        
        # Priority: high-impact, quick-win first
        content = f"""## Recommendations

**Total Recommendations:** {len(all_recs)}

### Immediate (Week 1-2)
{chr(10).join(f'- {r}' for r in all_recs[:5]) if all_recs else 'None'}

### Short-term (Month 1-2)
{chr(10).join(f'- {r}' for r in all_recs[5:12]) if len(all_recs) > 5 else 'None'}

### Medium-term (Month 3-6)
{chr(10).join(f'- {r}' for r in all_recs[12:20]) if len(all_recs) > 12 else 'None'}

### Strategic (Month 6+)
{chr(10).join(f'- {r}' for r in all_recs[20:]) if len(all_recs) > 20 else 'None'}
"""
        return ReportSection(title="Recommendations", content=content, data={"recommendations": all_recs})

    async def _section_appendix_data(self, agent_results, idea, depth) -> ReportSection:
        content = f"""## Appendix: Raw Data

### Agent Outputs Summary
"""
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            content += f"\n**{agent_name.replace('_', ' ').title()}:** {json.dumps(output, default=str)[:500]}...\n"
        
        content += f"""
### Session Metadata
- **Generated:** {datetime.utcnow().isoformat()}
- **Depth:** {depth}
- **Agents Run:** {len([k for k in agent_results.keys() if k != "report_generator"])}
"""
        return ReportSection(title="Appendix: Raw Data", content=content, data={"raw_outputs": {k: v.get("output", {}) for k, v in agent_results.items() if k != "report_generator"}})

    # Investor-specific sections
    async def _section_problem_solution(self, agent_results, idea, depth) -> ReportSection:
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        sf = agent_results.get("solution_fit", {}).get("output", {})
        
        content = f"""## Problem & Solution

### The Problem
**Pain Score:** {pp.get('pain_score', 0):.1f}/10 | **WTP Signals:** {pp.get('wtp_signals', 0)} | **Evidence:** {pp.get('evidence_count', 0)}

**Top Pain Points:**
{chr(10).join(f'- {p}' for p in pp.get('top_pain_points', [])[:5])}

### The Solution
**Fit Score:** {sf.get('solution_fit_analysis', {}).get('overall_fit_score', 0):.1f}/10

**Key Differentiators:**
{chr(10).join(f'- {d}' for d in sf.get('unique_differentiators', [])[:3])}

**MVP Scope:** {sf.get('time_to_mvp_months', 0)} months to launch
"""
        return ReportSection(title="Problem & Solution", content=content, data={})

    async def _section_market_opportunity(self, agent_results, idea, depth) -> ReportSection:
        mr = agent_results.get("market_research", {}).get("output", {})
        market_data = mr.get("market_data", {}) if mr else {}
        
        content = f"""## Market Opportunity

**TAM:** ${market_data.get('tam_usd', 0):,.0f} | **SAM:** ${market_data.get('sam_usd', 0):,.0f} | **SOM:** ${market_data.get('som_usd', 0):,.0f}

**Growth:** {market_data.get('market_growth_rate', 0):.1%} annually | **Maturity:** {market_data.get('market_maturity', 'Unknown').title()}

**Why Now:**
{chr(10).join(f'- {t}' for t in mr.get('top_trends', [])[:4]) if mr.get('top_trends') else '- Market timing favorable'}
"""
        return ReportSection(title="Market Opportunity", content=content, data={})

    async def _section_traction_validation(self, agent_results, idea, depth) -> ReportSection:
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        bm = agent_results.get("business_model", {}).get("output", {})
        
        content = f"""## Traction & Validation

**Pain Validation:** {pp.get('pain_score', 0):.1f}/10 ({pp.get('evidence_count', 0)} evidence points, {pp.get('wtp_signals', 0)} WTP signals)

**Business Model:** {bm.get('business_model_validation', {}).get('overall_score', 0):.1f}/10

**Unit Economics:** LTV:CAC {bm.get('pricing_analysis', {}).get('ltv_cac_ratio', 0):.1f}x | Payback {bm.get('pricing_analysis', {}).get('payback_months', 0):.1f}mo
"""
        return ReportSection(title="Traction & Validation", content=content, data={})

    async def _section_financial_projections(self, agent_results, idea, depth) -> ReportSection:
        bm = agent_results.get("business_model", {}).get("output", {})
        projections = bm.get("financial_projections", {})
        milestones = projections.get("milestones", {})
        funding = projections.get("funding_needs", {})
        
        content = f"""## Financial Projections

| Metric | Month 12 | Month 24 | Month 36 |
|--------|----------|----------|----------|
| Revenue | ${milestones.get('month_12_revenue', 0):,.0f} | ${milestones.get('month_24_revenue', 0):,.0f} | ${milestones.get('month_36_revenue', 0):,.0f} |

**Key Milestones:**
- First Profitable Month: {milestones.get('first_profitable_month', 'N/A')}
- Breakeven Month: {milestones.get('breakeven_month', 'N/A')}

**Funding Requirements:**
- Pre-Seed: ${funding.get('pre_seed', 0):,.0f}
- Seed: ${funding.get('seed', 0):,.0f}
- Series A: ${funding.get('series_a', 0):,.0f}
"""
        return ReportSection(title="Financial Projections", content=content, data={})

    async def _section_team_and_risks(self, agent_results, idea, depth) -> ReportSection:
        sf = agent_results.get("solution_fit", {}).get("output", {})
        skills = sf.get("required_team_skills", [])
        risks = []
        
        for agent_name, result in agent_results.items():
            if agent_name != "report_generator":
                output = result.get("output", {})
                risks.extend(output.get("gtm_strategy", {}).get("risks", []) or output.get("risks", []))
        
        content = f"""## Team & Risks

**Required Skills:** {', '.join(skills[:8])}

**Key Risks:**
{chr(10).join(f'- {r}' for r in risks[:8]) if risks else 'None identified'}
"""
        return ReportSection(title="Team & Risks", content=content, data={})

    async def _section_investment_ask(self, agent_results, idea, depth) -> ReportSection:
        bm = agent_results.get("business_model", {}).get("output", {})
        funding = bm.get("financial_projections", {}).get("funding_needs", {})
        
        content = f"""## Investment Ask

**Recommended Raise:** ${funding.get('seed', 0):,.0f} (Seed)

**Use of Funds:**
- Product Development: 40%
- GTM (Marketing/Sales): 35%
- Team: 20%
- Operations: 5%

**Milestones This Round:**
- MVP Launch & First Customers
- $10k MRR
- Validated CAC < ${bm.get('pricing_analysis', {}).get('payback_months', 12) * 100:.0f}
- LTV:CAC > 3x

**Next Round:** Series A at ${funding.get('series_a', 0):,.0f} (Month 18-24)
"""
        return ReportSection(title="Investment Ask", content=content, data={})

    # Team-specific sections
    async def _section_key_findings(self, agent_results, idea, depth) -> ReportSection:
        findings = []
        
        mr = agent_results.get("market_research", {}).get("output", {})
        if mr:
            findings.append(f"Market: ${mr.get('market_data', {}).get('tam_usd', 0):,.0f} TAM, {mr.get('market_data', {}).get('market_growth_rate', 0):.0%} growth")
        
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        if pp:
            findings.append(f"Pain: {pp.get('pain_score', 0):.1f}/10 score, {pp.get('wtp_signals', 0)} WTP signals")
        
        sf = agent_results.get("solution_fit", {}).get("output", {})
        if sf:
            findings.append(f"Fit: {sf.get('solution_fit_analysis', {}).get('overall_fit_score', 0):.1f}/10, {sf.get('time_to_mvp_months', 0)}mo to MVP")
        
        bm = agent_results.get("business_model", {}).get("output", {})
        if bm:
            findings.append(f"BizModel: LTV:CAC {bm.get('pricing_analysis', {}).get('ltv_cac_ratio', 0):.1f}x, Payback {bm.get('pricing_analysis', {}).get('payback_months', 0):.1f}mo")
        
        content = f"""## Key Findings

{chr(10).join(f'- {f}' for f in findings)}

### Decision: **{self._make_decision(agent_results)[0]}** ({self._make_decision(agent_results)[1]:.0%} confidence)
"""
        return ReportSection(title="Key Findings", content=content, data={})

    async def _section_action_items(self, agent_results, idea, depth) -> ReportSection:
        all_recs = []
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            recs = output.get("recommendations", [])
            for r in recs[:3]:
                all_recs.append(f"[{agent_name.replace('_', ' ').title()}] {r}")
        
        content = f"""## Action Items

### This Week
{chr(10).join(f'- [ ] {r}' for r in all_recs[:5]) if all_recs else 'None'}

### This Month
{chr(10).join(f'- [ ] {r}' for r in all_recs[5:12]) if len(all_recs) > 5 else 'None'}

### This Quarter
{chr(10).join(f'- [ ] {r}' for r in all_recs[12:20]) if len(all_recs) > 12 else 'None'}
"""
        return ReportSection(title="Action Items", content=content, data={})

    async def _section_product_priorities(self, agent_results, idea, depth) -> ReportSection:
        sf = agent_results.get("solution_fit", {}).get("output", {})
        features = sf.get("features", [])
        roadmap = sf.get("roadmap", {})
        
        content = f"""## Product Priorities

### MVP Features ({roadmap.get('mvp', {}).get('timeline_months', 0)} months)
{chr(10).join(f'- **{f.get("name", "")}** (Impact: {f.get("impact_score", 0)}/10, Effort: {f.get("effort_score", 0)}/10) - {f.get("rationale", "")[:80]}' for f in features if f.get("priority") == "high")}

### V1 Features
{chr(10).join(f'- **{f.get("name", "")}** - {f.get("rationale", "")[:80]}' for f in features if f.get("priority") == "medium")[:3]}

### Technical Risks to Address
{chr(10).join(f'- ⚠️ {r}' for r in sf.get('technical_risks', [])[:5])}
"""
        return ReportSection(title="Product Priorities", content=content, data={})

    async def _section_gtm_priorities(self, agent_results, idea, depth) -> ReportSection:
        gtm = agent_results.get("gtm_strategy", {}).get("output", {})
        strategy = gtm.get("gtm_strategy", {}) if gtm else {}
        channels = strategy.get("channel_strategy", {})
        acquisition = strategy.get("acquisition_model", {})
        
        content = f"""## GTM Priorities

### Primary Channels
{chr(10).join(f'- **{c}**' for c in channels.get('recommended_channels', [])[:3])}

### Blended CAC Target: ${acquisition.get('blended_cac', 0):,.0f}
### Monthly Capacity: {acquisition.get('monthly_customer_capacity', 0)} customers

### Launch Phases
{chr(10).join(f'- **{p.get("phase", "")}** ({p.get("duration_weeks", 0)}w): {", ".join(p.get("objectives", [])[:2])}' for p in strategy.get('launch_plan', {}).get('phases', [])[:3])}
"""
        return ReportSection(title="GTM Priorities", content=content, data={})

    async def _section_metrics_to_track(self, agent_results, idea, depth) -> ReportSection:
        gtm = agent_results.get("gtm_strategy", {}).get("output", {})
        metrics = gtm.get("gtm_strategy", {}).get("metrics_dashboard", {}) if gtm else {}
        
        content = f"""## Metrics to Track

### Leading Indicators (Weekly)
{chr(10).join(f'- {m}' for m in metrics.get('leading_indicators', [])[:6])}

### Lagging Indicators (Monthly)
{chr(10).join(f'- {m}' for m in metrics.get('lagging_indicators', [])[:6])}

### Board Metrics
{chr(10).join(f'- {m}' for m in metrics.get('board_metrics', []))}
"""
        return ReportSection(title="Metrics to Track", content=content, data={})

    async def _section_risks_and_mitigations(self, agent_results, idea, depth) -> ReportSection:
        all_risks = []
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            risks = output.get("gtm_strategy", {}).get("risks", []) or output.get("risks", [])
            for r in risks:
                all_risks.append(f"[{agent_name.replace('_', ' ').title()}] {r}")
        
        content = f"""## Risks & Mitigations

{chr(10).join(f'**Risk:** {r}{chr(10)}**Mitigation:** [Add specific mitigation]{chr(10)}' for r in all_risks[:8]) if all_risks else 'No significant risks identified'}
"""
        return ReportSection(title="Risks & Mitigations", content=content, data={})

    # ==================== Rendering ====================
    
    async def _generate_executive_summary(
        self,
        idea: str,
        agent_results: Dict[str, Any],
        decision: str,
        confidence: float,
        audience: str
    ) -> str:
        """Generate executive summary."""
        
        mr = agent_results.get("market_research", {}).get("output", {})
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        sf = agent_results.get("solution_fit", {}).get("output", {})
        bm = agent_results.get("business_model", {}).get("output", {})
        gtm = agent_results.get("gtm_strategy", {}).get("output", {})
        
        market_data = mr.get("market_data", {}) if mr else {}
        
        if audience == "investors":
            return f"""# Executive Summary

**{idea}** — {decision} ({confidence:.0%} confidence)

## Investment Highlights
- **Market:** ${market_data.get('tam_usd', 0):,.0f} TAM, {market_data.get('market_growth_rate', 0):.0%} growth
- **Pain Validated:** {pp.get('pain_score', 0):.1f}/10 with {pp.get('wtp_signals', 0)} WTP signals
- **Solution Fit:** {sf.get('solution_fit_analysis', {}).get('overall_fit_score', 0):.1f}/10
- **Unit Economics:** LTV:CAC {bm.get('pricing_analysis', {}).get('ltv_cac_ratio', 0):.1f}x, {bm.get('pricing_analysis', {}).get('payback_months', 0):.1f}mo payback
- **GTM:** {len(gtm.get('gtm_strategy', {}).get('channel_strategy', {}).get('recommended_channels', []))} priority channels, ${gtm.get('gtm_strategy', {}).get('acquisition_model', {}).get('blended_cac', 0):,.0f} blended CAC

## The Opportunity
{market_data.get('tam_usd', 0):,.0f} market growing at {market_data.get('market_growth_rate', 0):.0%} with validated pain points and a differentiated solution achieving strong unit economics.

## Ask
${bm.get('financial_projections', {}).get('funding_needs', {}).get('seed', 0):,.0f} Seed to reach $10k MRR and Series A readiness.
"""
        else:
            return f"""# Executive Summary

**Decision: {decision}** (Confidence: {confidence:.0%})

## Validation Results
| Dimension | Score | Status |
|-----------|-------|--------|
| Market | {market_data.get('tam_usd', 0)/1e8:.1f}/10 | {'✅' if market_data.get('tam_usd', 0) > 1e8 else '⚠️'} |
| Pain Points | {pp.get('pain_score', 0):.1f}/10 | {'✅' if pp.get('pain_score', 0) >= 6 else '⚠️'} |
| Solution Fit | {sf.get('solution_fit_analysis', {}).get('overall_fit_score', 0):.1f}/10 | {'✅' if sf.get('solution_fit_analysis', {}).get('overall_fit_score', 0) >= 6 else '⚠️'} |
| Business Model | {bm.get('business_model_validation', {}).get('overall_score', 0):.1f}/10 | {'✅' if bm.get('business_model_validation', {}).get('overall_score', 0) >= 6 else '⚠️'} |
| GTM | {gtm.get('gtm_strategy', {}).get('acquisition_model', {}).get('ltv_cac_ratio', 0):.1f}x LTV:CAC | {'✅' if gtm.get('gtm_strategy', {}).get('acquisition_model', {}).get('ltv_cac_ratio', 0) >= 3 else '⚠️'} |

## Key Insights
- **Market:** ${market_data.get('tam_usd', 0):,.0f} TAM, {market_data.get('market_growth_rate', 0):.0%} growth
- **Pain:** {pp.get('pain_score', 0):.1f}/10 with {pp.get('wtp_signals', 0)} WTP signals
- **Solution:** {sf.get('time_to_mvp_months', 0)} months to MVP, {len(sf.get('unique_differentiators', []))} differentiators
- **Economics:** LTV:CAC {bm.get('pricing_analysis', {}).get('ltv_cac_ratio', 0):.1f}x, {bm.get('pricing_analysis', {}).get('payback_months', 0):.1f}mo payback
- **GTM:** {len(gtm.get('gtm_strategy', {}).get('channel_strategy', {}).get('recommended_channels', []))} channels, ${gtm.get('gtm_strategy', {}).get('acquisition_model', {}).get('blended_cac', 0):,.0f} CAC

## Recommendation
{self._get_decision_recommendation(decision)}
"""

    def _get_decision_recommendation(self, decision: str) -> str:
        if decision == "GO":
            return "✅ **PROCEED** — Strong validation across all dimensions. Execute GTM plan and begin fundraising."
        elif decision == "CONDITIONAL":
            return "⚠️ **CONDITIONAL GO** — Address identified risks before full commitment. Focus on: improving pain validation, strengthening unit economics, or reducing technical risk."
        else:
            return "❌ **NO GO** — Insufficient validation. Fundamental issues with market size, pain severity, or business model viability. Consider pivot or deeper research."

    def _extract_key_metrics(self, agent_results: Dict[str, Any]) -> Dict[str, Any]:
        """Extract key metrics from all agents."""
        metrics = {}
        
        mr = agent_results.get("market_research", {}).get("output", {})
        if mr:
            md = mr.get("market_data", {})
            metrics.update({
                "tam_usd": md.get("tam_usd", 0),
                "sam_usd": md.get("sam_usd", 0),
                "som_usd": md.get("som_usd", 0),
                "market_growth_rate": md.get("market_growth_rate", 0),
            })
        
        pp = agent_results.get("pain_point_validation", {}).get("output", {})
        if pp:
            metrics.update({
                "pain_score": pp.get("pain_score", 0),
                "wtp_signals": pp.get("wtp_signals", 0),
                "evidence_count": pp.get("evidence_count", 0),
            })
        
        sf = agent_results.get("solution_fit", {}).get("output", {})
        if sf:
            fit = sf.get("solution_fit_analysis", {})
            metrics.update({
                "overall_fit_score": fit.get("overall_fit_score", 0),
                "time_to_mvp_months": sf.get("time_to_mvp_months", 0),
            })
        
        bm = agent_results.get("business_model", {}).get("output", {})
        if bm:
            pricing = bm.get("pricing_analysis", {})
            metrics.update({
                "ltv_cac_ratio": pricing.get("ltv_cac_ratio", 0),
                "cac_payback_months": pricing.get("payback_months", 0),
                "gross_margin": pricing.get("gross_margin", 0),
            })
        
        gtm = agent_results.get("gtm_strategy", {}).get("output", {})
        if gtm:
            acq = gtm.get("gtm_strategy", {}).get("acquisition_model", {})
            metrics.update({
                "blended_cac": acq.get("blended_cac", 0),
                "monthly_customer_capacity": acq.get("monthly_customer_capacity", 0),
            })
        
        return metrics

    def _compile_risks(self, agent_results: Dict[str, Any]) -> List[str]:
        """Compile all risks from agent outputs."""
        risks = []
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            agent_risks = output.get("gtm_strategy", {}).get("risks", []) or output.get("risks", [])
            for r in agent_risks:
                risks.append(f"[{agent_name.replace('_', ' ').title()}] {r}")
        return risks

    def _compile_recommendations(self, agent_results: Dict[str, Any]) -> List[str]:
        """Compile all recommendations from agent outputs."""
        recs = []
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            output = result.get("output", {})
            agent_recs = output.get("recommendations", [])
            for r in agent_recs:
                recs.append(f"[{agent_name.replace('_', ' ').title()}] {r}")
        return recs

    def _create_appendices(self, agent_results: Dict[str, Any], template: Dict[str, Any]) -> Dict[str, Any]:
        """Create appendices with raw data."""
        if not template.get("include_raw_data", False):
            return {}
        
        appendices = {}
        for agent_name, result in agent_results.items():
            if agent_name == "report_generator":
                continue
            appendices[agent_name] = result.get("output", {})
        return appendices

    def _render_report(
        self,
        report: ValidationReport,
        format_type: str,
        audience: str
    ) -> str:
        """Render report in requested format."""
        
        if format_type == "markdown":
            return self._render_markdown(report, audience)
        elif format_type == "json":
            return json.dumps({
                "executive_summary": report.executive_summary,
                "decision": report.decision,
                "confidence": report.confidence,
                "key_metrics": report.key_metrics,
                "risks": report.risks,
                "recommendations": report.recommendations,
                "sections": [
                    {"title": s.title, "content": s.content, "data": s.data}
                    for s in report.sections
                ],
                "appendices": report.appendices
            }, indent=2, default=str)
        elif format_type == "html":
            return self._render_html(report, audience)
        else:
            return self._render_markdown(report, audience)

    def _render_markdown(self, report: ValidationReport, audience: str) -> str:
        """Render as Markdown."""
        md = [
            f"# Startup Validation Report: {report.decision}",
            f"**Decision:** {report.decision} | **Confidence:** {report.confidence:.0%} | **Audience:** {audience.title()}",
            f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
            "",
            "---",
            "",
            report.executive_summary,
            "",
            "---",
            ""
        ]
        
        for section in report.sections:
            if section.content:
                md.append(f"## {section.title}")
                md.append("")
                md.append(section.content)
                md.append("")
        
        if report.key_metrics:
            md.append("## Key Metrics")
            md.append("")
            for k, v in report.key_metrics.items():
                md.append(f"- **{k.replace('_', ' ').title()}:** {v}")
            md.append("")
        
        if report.risks:
            md.append("## Risks")
            md.append("")
            for r in report.risks:
                md.append(f"- ⚠️ {r}")
            md.append("")
        
        if report.recommendations:
            md.append("## Recommendations")
            md.append("")
            for r in report.recommendations:
                md.append(f"- 💡 {r}")
            md.append("")
        
        return "\n".join(md)

    def _render_html(self, report: ValidationReport, audience: str) -> str:
        """Render as HTML."""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Validation Report - {report.decision}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 900px; margin: 0 auto; padding: 2rem; line-height: 1.6; }}
        h1, h2, h3 {{ color: #1a1a2e; }}
        .decision {{ padding: 1rem; border-radius: 8px; font-weight: bold; display: inline-block; }}
        .decision-go {{ background: #d4edda; color: #155724; }}
        .decision-conditional {{ background: #fff3cd; color: #856404; }}
        .decision-no_go {{ background: #f8d7da; color: #721c24; }}
        .metric {{ display: inline-block; margin: 0.5rem 1rem 0.5rem 0; padding: 0.5rem 1rem; background: #f8f9fa; border-radius: 4px; }}
        pre {{ background: #f8f9fa; padding: 1rem; border-radius: 4px; overflow-x: auto; }}
        table {{ width: 100%; border-collapse: collapse; margin: 1rem 0; }}
        th, td {{ border: 1px solid #dee2e6; padding: 0.75rem; text-align: left; }}
        th {{ background: #f8f9fa; }}
    </style>
</head>
<body>
    <h1>Startup Validation Report</h1>
    <span class="decision decision-{report.decision.lower()}">{report.decision}</span>
    <p><strong>Confidence:</strong> {report.confidence:.0%} | <strong>Audience:</strong> {audience.title()} | <strong>Generated:</strong> {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}</p>
    
    <div>{report.executive_summary.replace(chr(10), '<br>')}</div>
"""
        
        for section in report.sections:
            if section.content:
                html += f"<h2>{section.title}</h2>\n<div>{section.content.replace(chr(10), '<br>')}</div>\n"
        
        html += "</body></html>"
        return html

    async def _save_artifacts(
        self,
        report: ValidationReport,
        rendered: str,
        format_type: str,
        audience: str
    ) -> Dict[str, str]:
        """Save report artifacts to state manager."""
        artifacts = {}
        
        if not self._session_id:
            return artifacts
        
        # Save rendered report
        ext = "md" if format_type == "markdown" else format_type
        report_name = f"validation_report_{audience}.{ext}"
        
        artifact_id = self.state_manager.save_artifact(
            session_id=self._session_id,
            name=report_name,
            content=rendered.encode(),
            metadata={"type": "validation_report", "audience": audience, "format": format_type}
        )
        artifacts[report_name] = artifact_id
        
        # Save structured data as JSON
        json_name = f"validation_report_{audience}.json"
        json_content = json.dumps({
            "decision": report.decision,
            "confidence": report.confidence,
            "key_metrics": report.key_metrics,
            "risks": report.risks,
            "recommendations": report.recommendations,
        }, indent=2, default=str)
        
        artifact_id = self.state_manager.save_artifact(
            session_id=self._session_id,
            name=json_name,
            content=json_content.encode(),
            metadata={"type": "validation_report_data", "audience": audience}
        )
        artifacts[json_name] = artifact_id
        
        return artifacts

    def _save_findings(self, result: Dict[str, Any]) -> None:
        """Save key findings to knowledge base."""
        if not self._session_id or not self._agent_id:
            return

        report = result.get("report", {})
        
        self.save_research_finding(
            finding=f"Report Generated: {report.get('decision', 'PENDING')} ({report.get('confidence', 0):.0%} confidence) for {result.get('audience', 'internal')} audience",
            source="report_generator",
            topic="report_generation",
            confidence=0.9,
            metadata={"decision": report.get('decision'), "audience": result.get('audience')}
        )


def create_report_generator_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
) -> ReportGeneratorAgent:
    """Create a configured report generator agent."""
    config = AgentConfig(
        role=AgentRole.WRITER,
        name="report_generator",
        system_prompt="""You are a Report Generator Agent specializing in compiling multi-agent validation results into comprehensive reports.
Your role is to synthesize findings from all validation agents into structured reports for different audiences.

Key responsibilities:
1. Compile agent outputs into coherent narrative
2. Generate executive summary with clear decision (GO/CONDITIONAL/NO_GO)
3. Create audience-specific reports (internal, investors, team)
4. Extract key metrics and create dashboards
5. Synthesize risks and recommendations across all agents
6. Render in multiple formats (Markdown, JSON, HTML)

Methodology:
- Use weighted decision framework from all agent scores
- Tailor content depth and focus per audience
- Lead with decision and confidence
- Include evidence-backed claims with citations
- Provide actionable next steps

Audience Profiles:
- **Internal:** Full detail, raw data, all methodology
- **Investors:** Concise, highlight traction/metrics, clear ask
- **Team:** Action-oriented, priorities, metrics to track

Output: Structured report with executive summary, sections, metrics, risks, recommendations, and artifacts.""",
        task_type=TaskType.COMPLEX,
        temperature=0.3,
    )

    return ReportGeneratorAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client
    )