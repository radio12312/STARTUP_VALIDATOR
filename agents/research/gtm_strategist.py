"""GTM Strategist Agent - Develops go-to-market strategy and customer acquisition plan.

Creates comprehensive GTM strategy including channel analysis, positioning,
acquisition modeling, and launch planning.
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
class GTMStrategy:
    """Complete GTM strategy."""
    positioning: Dict[str, Any] = field(default_factory=dict)
    channel_strategy: Dict[str, Any] = field(default_factory=dict)
    acquisition_model: Dict[str, Any] = field(default_factory=dict)
    launch_plan: Dict[str, Any] = field(default_factory=dict)
    metrics_dashboard: Dict[str, Any] = field(default_factory=dict)
    budget_allocation: Dict[str, Any] = field(default_factory=dict)
    timeline: Dict[str, Any] = field(default_factory=dict)
    risks: List[str] = field(default_factory=list)
    confidence: float = 0.0


@dataclass
class ChannelAnalysis:
    """Analysis of a single acquisition channel."""
    channel: str
    description: str
    target_segment: str
    cost_per_lead: float
    conversion_rate: float
    cac: float
    time_to_result: str  # immediate, short, medium, long
    scalability: str  # low, medium, high
    expertise_required: str  # low, medium, high
    priority: str  # high, medium, low
    rationale: str = ""


class GTMStrategistAgent(BaseAgent):
    """Agent for developing go-to-market strategy."""

    CHANNELS = [
        "content_marketing_seo",
        "paid_search",
        "paid_social",
        "outbound_sales",
        "partnerships_channel",
        "product_led_growth",
        "community_building",
        "email_marketing",
        "referral_program",
        "events_webinars",
        "account_based_marketing",
        "pr_analyst_relations"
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
        """Execute GTM strategy development."""
        idea = context.input_data.get("idea", "")
        depth = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        market_data = context.input_data.get("market_data", {})
        competitors = context.input_data.get("competitors", [])
        solution_fit = context.input_data.get("solution_fit", {})
        business_model = context.input_data.get("business_model", {})
        pain_points = context.input_data.get("validated_pain_points", [])
        pricing = business_model.get("pricing_analysis", {})

        logger.info(f"Starting GTM strategy for: {idea}")

        # 1. Develop positioning and messaging
        positioning = await self._develop_positioning(idea, market_data, competitors, pain_points, solution_fit)

        # 2. Analyze and prioritize channels
        channels = await self._analyze_channels(
            idea, positioning, market_data, competitors, business_model, depth
        )

        # 3. Build acquisition model
        acquisition = await self._build_acquisition_model(
            channels, business_model, market_data, pricing
        )

        # 4. Create launch plan
        launch = await self._create_launch_plan(
            idea, positioning, channels, acquisition, depth
        )

        # 5. Define metrics and budget
        metrics = self._define_metrics(acquisition, launch)
        budget = self._allocate_budget(channels, business_model, acquisition)

        # 6. Create timeline
        timeline = self._create_timeline(launch, depth)

        # 7. Identify risks
        risks = self._identify_gtm_risks(positioning, channels, acquisition, budget)

        # Compile results
        result = {
            "idea": idea,
            "gtm_strategy": {
                "positioning": positioning,
                "channel_strategy": {
                    "analyzed_channels": len(channels),
                    "recommended_channels": [c.channel for c in channels if c.priority == "high"],
                    "channel_details": [
                        {
                            "channel": c.channel,
                            "description": c.description,
                            "target_segment": c.target_segment,
                            "cac": c.cac,
                            "conversion_rate": c.conversion_rate,
                            "time_to_result": c.time_to_result,
                            "scalability": c.scalability,
                            "priority": c.priority,
                            "rationale": c.rationale,
                        }
                        for c in channels
                    ]
                },
                "acquisition_model": acquisition,
                "launch_plan": launch,
                "metrics_dashboard": metrics,
                "budget_allocation": budget,
                "timeline": timeline,
                "risks": risks,
            },
            "confidence": min(len(pain_points) * 0.1 + len(market_data.get("sources", [])) * 0.05, 1.0),
            "completed_at": datetime.utcnow().isoformat(),
        }

        # Save findings
        self._save_findings(result)

        return {"output": result}

    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate GTM strategy output."""
        gtm_output = output.get("output", {})
        strategy = gtm_output.get("gtm_strategy", {})
        channels = strategy.get("channel_strategy", {})
        launch = strategy.get("launch_plan", {})

        summary = f"""
        GTM Strategy for: {gtm_output.get('idea', 'Unknown')}
        Positioning: {positioning.get('statement', 'N/A')[:100] if (positioning := strategy.get('positioning')) else 'N/A'}
        High-Priority Channels: {', '.join(channels.get('recommended_channels', []))}
        Launch Phases: {len(launch.get('phases', []))}
        First 90 Days Budget: ${budget.get('first_90_days', 0):,.0f if (budget := strategy.get('budget_allocation')) else 0}
        """

        return await self.audit_output(
            prompt=f"GTM strategy for startup idea",
            output=summary,
            task_id=self.task_id
        )

    async def _develop_positioning(
        self,
        idea: str,
        market_data: Dict[str, Any],
        competitors: List[Dict[str, Any]],
        pain_points: List[str],
        solution_fit: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Develop positioning statement and messaging framework."""
        
        differentiators = solution_fit.get("unique_differentiators", [])
        
        prompt = f"""Develop positioning and messaging for this startup:

Idea: {idea}
Market: {market_data.get('market_maturity', 'unknown')} market, ${market_data.get('tam_usd', 0):,.0f} TAM
Pain Points: {', '.join(pain_points[:5])}
Differentiators: {', '.join(differentiators[:5])}
Competitors: {len(competitors)} identified
Solution Fit: {solution_fit.get('overall_fit_score', 0):.1f}/10

Create:
1. Positioning statement (Geoffrey Moore format)
2. Tagline (5-7 words)
3. Value proposition (3 pillars)
4. Key messages for each segment
5. Competitive positioning map
6. Objection handling

Return ONLY JSON:
{{
  "statement": "For [target] who [need], [product] is a [category] that [benefit]. Unlike [competitors], [differentiation].",
  "tagline": "short memorable phrase",
  "value_propositions": [
    {{"pillar": "name", "description": "...", "proof": "..."}},
    ...
  ],
  "key_messages": {{"segment1": ["msg1", "msg2"], "segment2": [...]}},
  "competitive_position": "where we sit vs competitors",
  "objection_handling": {{"objection": "response", ...}}
}}"""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "statement": {"type": "string"},
                    "tagline": {"type": "string"},
                    "value_propositions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "pillar": {"type": "string"},
                                "description": {"type": "string"},
                                "proof": {"type": "string"}
                            }
                        }
                    },
                    "key_messages": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"}}},
                    "competitive_position": {"type": "string"},
                    "objection_handling": {"type": "object", "additionalProperties": {"type": "string"}}
                }
            }
        )

        if isinstance(response, dict):
            return response

        return {
            "statement": f"For teams struggling with {pain_points[0] if pain_points else 'inefficiency'}, our solution provides automated workflow.",
            "tagline": "Work smarter, not harder",
            "value_propositions": [{"pillar": "Efficiency", "description": "Save 10hrs/week", "proof": "Beta data"}],
            "key_messages": {},
            "competitive_position": "Differentiated on automation depth",
            "objection_handling": {}
        }

    async def _analyze_channels(
        self,
        idea: str,
        positioning: Dict[str, Any],
        market_data: Dict[str, Any],
        competitors: List[Dict[str, Any]],
        business_model: Dict[str, Any],
        depth: str
    ) -> List[ChannelAnalysis]:
        """Analyze and prioritize acquisition channels."""
        
        # Select channels based on depth
        if depth == "mvp":
            channels_to_analyze = self.CHANNELS[:6]
        elif depth == "standard":
            channels_to_analyze = self.CHANNELS[:9]
        else:
            channels_to_analyze = self.CHANNELS

        # Determine business type for channel fit
        bm_canvas = business_model.get("canvas", {})
        revenue_streams = bm_canvas.get("revenue_streams", {}).get("content", "")
        is_b2b = "b2b" in revenue_streams.lower() or "enterprise" in revenue_streams.lower() or "saas" in revenue_streams.lower()
        
        prompt = f"""Analyze acquisition channels for this startup:

Idea: {idea}
Positioning: {positioning.get('statement', 'N/A')}
Business Type: {'B2B' if is_b2b else 'B2C'}
Market Maturity: {market_data.get('market_maturity', 'unknown')}
Avg Deal Size: ${business_model.get('pricing_analysis', {}).get('recommended_model', {}).get('tiers', ['$99'])[0] if business_model.get('pricing_analysis', {}).get('recommended_model') else '$99'}
Competitors: {len(competitors)} active

For each channel, estimate:
1. Target segment fit
2. Cost per lead (USD)
3. Conversion rate (lead to customer)
4. CAC (cost per acquisition)
5. Time to first result
6. Scalability
7. Expertise required
8. Priority (high/medium/low)
9. Rationale

Channels to analyze: {', '.join(channels_to_analyze)}

Return ONLY JSON array of channel objects."""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "channel": {"type": "string"},
                        "description": {"type": "string"},
                        "target_segment": {"type": "string"},
                        "cost_per_lead": {"type": "number"},
                        "conversion_rate": {"type": "number"},
                        "cac": {"type": "number"},
                        "time_to_result": {"type": "string", "enum": ["immediate", "short", "medium", "long"]},
                        "scalability": {"type": "string", "enum": ["low", "medium", "high"]},
                        "expertise_required": {"type": "string", "enum": ["low", "medium", "high"]},
                        "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                        "rationale": {"type": "string"}
                    }
                }
            }
        )

        channels = []
        if isinstance(response, list):
            for c in response:
                channels.append(ChannelAnalysis(**c))
        else:
            # Fallback with defaults
            channels = self._get_default_channels(is_b2b, channels_to_analyze)

        # Sort by priority then CAC
        priority_order = {"high": 0, "medium": 1, "low": 2}
        channels.sort(key=lambda c: (priority_order.get(c.priority, 3), c.cac))

        return channels

    def _get_default_channels(self, is_b2b: bool, channel_list: List[str]) -> List[ChannelAnalysis]:
        """Get default channel analysis when LLM fails."""
        defaults = {
            "content_marketing_seo": ChannelAnalysis(
                channel="content_marketing_seo",
                description="SEO-optimized content targeting problem keywords",
                target_segment="All",
                cost_per_lead=50,
                conversion_rate=0.02,
                cac=2500,
                time_to_result="medium",
                scalability="high",
                expertise_required="medium",
                priority="high" if not is_b2b else "medium",
                rationale="Builds long-term organic pipeline"
            ),
            "paid_search": ChannelAnalysis(
                channel="paid_search",
                description="Google Ads for high-intent keywords",
                target_segment="Active buyers",
                cost_per_lead=100,
                conversion_rate=0.05,
                cac=2000,
                time_to_result="immediate",
                scalability="medium",
                expertise_required="medium",
                priority="high",
                rationale="Fastest path to revenue"
            ),
            "outbound_sales": ChannelAnalysis(
                channel="outbound_sales",
                description="Cold email/LinkedIn to target accounts",
                target_segment="Enterprise" if is_b2b else "SMB",
                cost_per_lead=200,
                conversion_rate=0.03,
                cac=6500,
                time_to_result="short",
                scalability="low",
                expertise_required="high",
                priority="high" if is_b2b else "low",
                rationale="Essential for B2B enterprise sales"
            ),
            "product_led_growth": ChannelAnalysis(
                channel="product_led_growth",
                description="Free tier/freemium driving self-serve adoption",
                target_segment="SMB/Individual",
                cost_per_lead=10,
                conversion_rate=0.15,
                cac=67,
                time_to_result="medium",
                scalability="high",
                expertise_required="high",
                priority="high" if not is_b2b else "medium",
                rationale="Lowest CAC at scale"
            ),
            "partnerships_channel": ChannelAnalysis(
                channel="partnerships_channel",
                description="Integration partnerships and channel sales",
                target_segment="Mid-market/Enterprise",
                cost_per_lead=500,
                conversion_rate=0.10,
                cac=5000,
                time_to_result="long",
                scalability="medium",
                expertise_required="high",
                priority="medium",
                rationale="High leverage but slow to build"
            ),
        }
        return [defaults.get(c, ChannelAnalysis(
            channel=c,
            description=f"Default {c} channel",
            target_segment="All",
            cost_per_lead=100,
            conversion_rate=0.03,
            cac=3000,
            time_to_result="medium",
            scalability="medium",
            expertise_required="medium",
            priority="low",
            rationale="Default placeholder"
        )) for c in channel_list]

    async def _build_acquisition_model(
        self,
        channels: List[ChannelAnalysis],
        business_model: Dict[str, Any],
        market_data: Dict[str, Any],
        pricing: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Build customer acquisition model."""
        
        high_priority = [c for c in channels if c.priority == "high"]
        medium_priority = [c for c in channels if c.priority == "medium"]
        
        # Blended CAC
        total_weight = sum(1 for c in high_priority) + sum(0.5 for c in medium_priority)
        blended_cac = (
            sum(c.cac for c in high_priority) + 
            sum(c.cac * 0.5 for c in medium_priority)
        ) / max(total_weight, 1)
        
        # Monthly acquisition capacity
        monthly_leads = sum(100 if c.scalability == "high" else 50 if c.scalability == "medium" else 20 for c in high_priority)
        monthly_customers = monthly_leads * sum(c.conversion_rate for c in high_priority) / max(len(high_priority), 1)
        
        # Revenue per customer
        rec_model = pricing.get("recommended_model", {})
        tiers = rec_model.get("tiers", ["$99/mo"])
        avg_price = sum(float(t.split("$")[1].split("/")[0]) for t in tiers if "$" in t) / max(len(tiers), 1)
        annual_value = avg_price * 12
        
        # Payback
        payback_months = blended_cac / (annual_value / 12 * 0.7) if annual_value > 0 else 12
        
        return {
            "blended_cac": round(blended_cac, 0),
            "channels_contributing": len(high_priority) + len(medium_priority),
            "monthly_lead_capacity": monthly_leads,
            "monthly_customer_capacity": round(monthly_customers, 1),
            "avg_annual_value": round(annual_value, 0),
            "payback_months": round(payback_months, 1),
            "ltv_cac_ratio": round(annual_value * 3 / blended_cac, 1) if blended_cac > 0 else 0,  # Assume 3yr LTV
            "channel_mix": {
                "high_priority": [c.channel for c in high_priority],
                "medium_priority": [c.channel for c in medium_priority],
            },
            "assumptions": {
                "ltv_years": 3,
                "gross_margin": 0.7,
                "churn_rate": 0.05
            }
        }

    async def _create_launch_plan(
        self,
        idea: str,
        positioning: Dict[str, Any],
        channels: List[ChannelAnalysis],
        acquisition: Dict[str, Any],
        depth: str
    ) -> Dict[str, Any]:
        """Create phased launch plan."""
        
        high_channels = [c.channel for c in channels if c.priority == "high"]
        
        prompt = f"""Create a phased launch plan for: {idea}

Positioning: {positioning.get('statement', 'N/A')}
High-Priority Channels: {', '.join(high_channels)}
Blended CAC: ${acquisition.get('blended_cac', 0):,.0f}
Monthly Capacity: {acquisition.get('monthly_customer_capacity', 0)} customers
Depth: {depth}

Create 3-4 phases with:
1. Phase name and duration
2. Objectives
3. Key activities per channel
4. Success metrics
5. Budget % allocation
6. Team needed

Return ONLY JSON array of phase objects."""

        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "phase": {"type": "string"},
                        "duration_weeks": {"type": "integer"},
                        "objectives": {"type": "array", "items": {"type": "string"}},
                        "activities": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"}}},
                        "metrics": {"type": "array", "items": {"type": "string"}},
                        "budget_pct": {"type": "number"},
                        "team_roles": {"type": "array", "items": {"type": "string"}}
                    }
                }
            }
        )

        if isinstance(response, list):
            return {"phases": response}

        # Fallback phases
        return {
            "phases": [
                {
                    "phase": "Foundation (Weeks 1-4)",
                    "duration_weeks": 4,
                    "objectives": ["Validate positioning", "Build MVP landing page", "Set up analytics"],
                    "activities": {"content_marketing_seo": ["Keyword research", "Pillar content"], "paid_search": ["Campaign setup", "Landing page optimization"]},
                    "metrics": ["Positioning clarity score", "Landing page conversion > 3%", "CAC < $3000"],
                    "budget_pct": 15,
                    "team_roles": ["Founder", "Marketer", "Developer"]
                },
                {
                    "phase": "Launch (Weeks 5-12)",
                    "duration_weeks": 8,
                    "objectives": ["Acquire first 50 customers", "Validate CAC", "Refine messaging"],
                    "activities": {"paid_search": ["Scale campaigns"], "outbound_sales": ["Start outreach"], "product_led_growth": ["Launch free tier"]},
                    "metrics": ["50 paying customers", "CAC within 20% of model", "NPS > 30"],
                    "budget_pct": 50,
                    "team_roles": ["Founder", "Marketer", "Sales", "Developer", "Support"]
                },
                {
                    "phase": "Scale (Weeks 13-24)",
                    "duration_weeks": 12,
                    "objectives": ["Reach $10k MRR", "Build repeatable process", "Hire team"],
                    "activities": {"content_marketing_seo": ["Scale content"], "partnerships_channel": ["Activate partners"], "referral_program": ["Launch program"]},
                    "metrics": ["$10k MRR", "CAC payback < 12mo", "3+ acquisition channels"],
                    "budget_pct": 35,
                    "team_roles": ["Founder", "Head of Marketing", "Sales Team", "CS", "Engineering"]
                }
            ]
        }

    def _define_metrics(self, acquisition: Dict[str, Any], launch: Dict[str, Any]) -> Dict[str, Any]:
        """Define GTM metrics dashboard."""
        return {
            "leading_indicators": [
                "Weekly qualified leads by channel",
                "Landing page conversion rate",
                "Email open/click rates",
                "Content engagement (views, time on page)",
                "Outbound response rate"
            ],
            "lagging_indicators": [
                "Monthly Recurring Revenue (MRR)",
                "Customer Acquisition Cost (CAC)",
                "LTV:CAC Ratio",
                "CAC Payback Period (months)",
                "Net Revenue Retention",
                "Churn Rate (logo & revenue)"
            ],
            "channel_metrics": {
                c: {
                    "target_cpl": 100,
                    "target_conversion": 0.03,
                    "target_cac": 3000
                } for c in acquisition.get("channel_mix", {}).get("high_priority", [])
            },
            "launch_kpis": [
                p.get("metrics", []) for p in launch.get("phases", [])
            ],
            "board_metrics": [
                "MRR Growth (MoM%)",
                "CAC Trend",
                "LTV:CAC",
                "Burn Multiple",
                "Runway (months)"
            ]
        }

    def _allocate_budget(
        self,
        channels: List[ChannelAnalysis],
        business_model: Dict[str, Any],
        acquisition: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Allocate budget across channels and phases."""
        
        # Estimate total budget from funding needs
        funding = business_model.get("financial_projections", {}).get("funding_needs", {})
        total_budget = funding.get("pre_seed", 150_000) * 0.6  # 60% to GTM
        
        high_priority = [c for c in channels if c.priority == "high"]
        medium_priority = [c for c in channels if c.priority == "medium"]
        
        # Allocate by priority and CAC efficiency
        budget = {}
        remaining = total_budget
        
        for c in high_priority:
            alloc = min(c.cac * 20, remaining * 0.3)  # 20 customers worth
            budget[c.channel] = round(alloc, -2)
            remaining -= alloc
        
        for c in medium_priority:
            alloc = min(c.cac * 10, remaining * 0.2)
            budget[c.channel] = round(alloc, -2)
            remaining -= alloc
        
        # Phase allocation
        phases = launch_plan_phases = []  # Would come from launch plan
        phase_budget = {
            "foundation": total_budget * 0.15,
            "launch": total_budget * 0.50,
            "scale": total_budget * 0.35
        }
        
        return {
            "total_gtm_budget": round(total_budget, -3),
            "by_channel": budget,
            "by_phase": {k: round(v, -3) for k, v in phase_budget.items()},
            "first_90_days": round(total_budget * 0.65, -3),
            "allocation_rationale": "Weighted toward high-priority, fast-feedback channels"
        }

    def _create_timeline(self, launch: Dict[str, Any], depth: str) -> Dict[str, Any]:
        """Create consolidated timeline."""
        phases = launch.get("phases", [])
        
        timeline = {}
        week = 1
        for phase in phases:
            duration = phase.get("duration_weeks", 4)
            timeline[f"Week {week}-{week + duration - 1}"] = {
                "phase": phase.get("phase", ""),
                "objectives": phase.get("objectives", []),
                "key_metrics": phase.get("metrics", [])
            }
            week += duration
        
        return {
            "total_weeks": week - 1,
            "phases": timeline,
            "milestones": [
                {"week": 4, "milestone": "Positioning validated, landing page live"},
                {"week": 8, "milestone": "First 10 paying customers"},
                {"week": 12, "milestone": "50 customers, CAC validated"},
                {"week": 24, "milestone": "$10k MRR, repeatable process"}
            ][:len(phases)]
        }

    def _identify_gtm_risks(
        self,
        positioning: Dict[str, Any],
        channels: List[ChannelAnalysis],
        acquisition: Dict[str, Any],
        budget: Dict[str, Any]
    ) -> List[str]:
        """Identify GTM-specific risks."""
        risks = []
        
        # Channel risks
        high_channels = [c for c in channels if c.priority == "high"]
        if len(high_channels) < 2:
            risks.append("Single-channel dependency - need at least 2 high-priority channels")
        
        paid_channels = [c for c in high_channels if "paid" in c.channel]
        if len(paid_channels) > len(high_channels) / 2:
            risks.append("Over-reliance on paid channels - diversify with organic")
        
        # CAC risks
        if acquisition.get("payback_months", 0) > 12:
            risks.append(f"CAC payback {acquisition.get('payback_months', 0):.1f} months exceeds 12-month target")
        
        if acquisition.get("ltv_cac_ratio", 0) < 3:
            risks.append(f"LTV:CAC ratio {acquisition.get('ltv_cac_ratio', 0):.1f} below 3x benchmark")
        
        # Budget risks
        if budget.get("total_gtm_budget", 0) < 50_000:
            risks.append("GTM budget under $50k may limit channel testing")
        
        # Positioning risks
        if not positioning.get("statement") or len(positioning.get("statement", "")) < 50:
            risks.append("Positioning statement needs refinement")
        
        # Team risks
        risks.append("Founder-led sales not scalable beyond $1M ARR - plan first sales hire")
        
        return risks

    def _save_findings(self, result: Dict[str, Any]) -> None:
        """Save key findings to knowledge base."""
        if not self._session_id or not self._agent_id:
            return

        strategy = result.get("gtm_strategy", {})
        channels = strategy.get("channel_strategy", {})
        acquisition = strategy.get("acquisition_model", {})

        self.save_research_finding(
            finding=f"GTM: {len(channels.get('recommended_channels', []))} high-priority channels, "
                    f"Blended CAC ${acquisition.get('blended_cac', 0):,.0f}, "
                    f"Payback {acquisition.get('payback_months', 0):.1f}mo, "
                    f"LTV:CAC {acquisition.get('ltv_cac_ratio', 0):.1f}x",
            source="gtm_strategist",
            topic="gtm_strategy",
            confidence=result.get("confidence", 0.5),
            metadata={"channels": channels.get('recommended_channels', [])}
        )

        for channel in channels.get("recommended_channels", [])[:3]:
            self.save_research_finding(
                finding=f"Priority Channel: {channel}",
                source="gtm_strategist",
                topic="channel_strategy",
                confidence=0.7
            )

        for risk in result.get("gtm_strategy", {}).get("risks", [])[:5]:
            self.save_research_finding(
                finding=f"GTM Risk: {risk}",
                source="gtm_strategist",
                topic="gtm_risks",
                confidence=0.8
            )


def create_gtm_strategist_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
) -> GTMStrategistAgent:
    """Create a configured GTM strategist agent."""
    config = AgentConfig(
        role=AgentRole.ANALYST,
        name="gtm_strategist",
        system_prompt="""You are a GTM Strategist Agent specializing in go-to-market strategy for startups.
Your role is to develop comprehensive GTM strategy including positioning, channel strategy,
acquisition modeling, launch planning, and metrics definition.

Key responsibilities:
1. Develop clear positioning and messaging framework
2. Analyze and prioritize customer acquisition channels
3. Build quantitative acquisition model (CAC, LTV, payback)
4. Create phased launch plan with milestones
5. Define metrics dashboard for tracking
6. Allocate budget across channels and phases

Methodology:
- Use validated pain points, solution fit, and business model as inputs
- Apply channel analysis framework (cost, conversion, time, scalability)
- Model blended CAC across channel mix
- Target benchmarks: LTV:CAC >= 3, Payback <= 12 months
- Phase launches: Foundation -> Launch -> Scale
- Define leading AND lagging indicators

Red flags:
- Single channel dependency
- CAC payback > 18 months
- LTV:CAC < 3
- No organic channel in mix
- Positioning not differentiated
- Budget < $50k for GTM
- No metrics-defined launch criteria

Output: Structured GTM strategy with channel priorities, acquisition model, launch phases, metrics, and budget.""",
        task_type=TaskType.COMPLEX,
        temperature=0.4,
    )

    return GTMStrategistAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client
    )