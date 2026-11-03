"""Market Research Agent - Analyzes market size, trends, and competition.

Performs TAM/SAM/SOM calculations, trend analysis, and competitor identification
using web search and financial modeling tools.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
import asyncio
import logging
import json
import re

from agents.base import BaseAgent, AgentConfig, AgentContext
from state.manager import StateManager
from models.router import ModelRouter, TaskType
from models.schemas import ProviderName
from audit.manager import AuditManager, AuditResult
from tools.mcp_client import AgentMCPClient
from state.schemas import AgentRole

logger = logging.getLogger(__name__)


@dataclass
class MarketData:
    """Structured market research data."""
    tam_usd: float = 0
    sam_usd: float = 0
    som_usd: float = 0
    market_growth_rate: float = 0
    top_trends: List[str] = field(default_factory=list)
    key_drivers: List[str] = field(default_factory=list)
    barriers_to_entry: List[str] = field(default_factory=list)
    market_maturity: str = "unknown"  # emerging, growing, mature, declining
    geographic_scope: str = "global"
    currency: str = "USD"
    sources: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    methodology: str = ""
    calculated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class CompetitorInfo:
    """Competitor information."""
    name: str
    description: str
    funding: Optional[str] = None
    employees: Optional[int] = None
    founded: Optional[int] = None
    website: Optional[str] = None
    key_products: List[str] = field(default_factory=list)
    target_market: Optional[str] = None
    business_model: Optional[str] = None
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    threat_level: str = "medium"  # low, medium, high


class MarketResearchAgent(BaseAgent):
    """Agent for comprehensive market research and sizing."""
    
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
        """Execute market research analysis."""
        idea = context.input_data.get("idea", "")
        depth = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        
        logger.info(f"Starting market research for: {idea}")
        
        # 1. Extract keywords and domain from idea
        keywords = await self._extract_keywords(idea)
        
        # 2. Search for market data
        market_data = await self._research_market_size(idea, keywords, depth)
        
        # 3. Identify trends
        trends = await self._identify_trends(keywords, depth)
        
        # 4. Find competitors
        competitors = await self._find_competitors(idea, keywords, depth)
        
        # 5. Analyze market dynamics
        dynamics = await self._analyze_market_dynamics(market_data, competitors, trends)
        
        # 6. Calculate TAM/SAM/SOM
        tam_sam_som = await self._calculate_tam_sam_som(idea, market_data, competitors)
        
        # Compile results
        result = {
            "idea": idea,
            "keywords": keywords,
            "market_data": {
                "tam_usd": tam_sam_som.tam_usd,
                "sam_usd": tam_sam_som.sam_usd,
                "som_usd": tam_sam_som.som_usd,
                "market_growth_rate": market_data.market_growth_rate,
                "market_maturity": market_data.market_maturity,
                "geographic_scope": market_data.geographic_scope,
                "currency": market_data.currency,
            },
            "top_trends": trends,
            "key_drivers": market_data.key_drivers,
            "barriers_to_entry": market_data.barriers_to_entry,
            "competitors": [
                {
                    "name": c.name,
                    "description": c.description,
                    "funding": c.funding,
                    "employees": c.employees,
                    "founded": c.founded,
                    "website": c.website,
                    "key_products": c.key_products,
                    "target_market": c.target_market,
                    "business_model": c.business_model,
                    "strengths": c.strengths,
                    "weaknesses": c.weaknesses,
                    "threat_level": c.threat_level,
                }
                for c in competitors
            ],
            "market_dynamics": dynamics,
            "methodology": tam_sam_som.methodology,
            "sources": market_data.sources,
            "confidence": market_data.confidence,
            "completed_at": datetime.utcnow().isoformat(),
        }
        
        # Save research findings
        self._save_findings(result)
        
        return {"output": result}
    
    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate market research output."""
        research_output = output.get("output", {})
        
        # Create summary for audit
        summary = f"""
        Market Research for: {research_output.get('idea', 'Unknown')}
        TAM: ${research_output.get('market_data', {}).get('tam_usd', 0):,.0f}
        SAM: ${research_output.get('market_data', {}).get('sam_usd', 0):,.0f}
        SOM: ${research_output.get('market_data', {}).get('som_usd', 0):,.0f}
        Growth Rate: {research_output.get('market_data', {}).get('market_growth_rate', 0):.1%}
        Competitors Found: {len(research_output.get('competitors', []))}
        Trends Identified: {len(research_output.get('top_trends', []))}
        Confidence: {research_output.get('confidence', 0):.2f}
        """
        
        return await self.audit_output(
            prompt=f"Market research for startup idea",
            output=summary,
            task_id=self.task_id
        )
    
    async def _extract_keywords(self, idea: str) -> List[str]:
        """Extract search keywords from the idea."""
        prompt = f"""Extract 5-8 specific search keywords/phrases for market research on this startup idea:

Idea: {idea}

Return ONLY a JSON array of strings, e.g., ["keyword1", "keyword2", ...]"""
        
        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={"type": "array", "items": {"type": "string"}}
        )
        
        if isinstance(response, list):
            return response[:8]
        
        # Fallback: simple extraction
        words = re.findall(r'\b[a-zA-Z]{4,}\b', idea.lower())
        stopwords = {'the', 'and', 'for', 'with', 'this', 'that', 'from', 'have', 'will', 'your', 'our', 'can', 'are'}
        keywords = [w for w in words if w not in stopwords]
        return list(set(keywords))[:8]
    
    async def _research_market_size(
        self,
        idea: str,
        keywords: List[str],
        depth: str
    ) -> MarketData:
        """Research market size and growth data."""
        market_data = MarketData()
        
        # Build search queries
        queries = [
            f"market size {' '.join(keywords[:3])} TAM SAM SOM 2024 2025",
            f"{' '.join(keywords[:3])} industry growth rate forecast",
            f"{' '.join(keywords[:3])} market trends drivers barriers",
        ]
        
        all_sources = []
        
        for query in queries:
            try:
                results = await self.web_search(query, num_results=5)
                all_sources.extend(results)
                
                # Extract data from results
                for result in results:
                    await self._extract_market_data_from_result(result, market_data)
                    
            except Exception as e:
                logger.warning(f"Search failed for query '{query}': {e}")
        
        # Use calculator for financial modeling if we have data
        if market_data.tam_usd > 0:
            try:
                # Validate with financial model
                model = await self.financial_model(
                    revenue=market_data.tam_usd * 0.01,  # Assume 1% penetration
                    revenue_growth_rate=market_data.market_growth_rate,
                    gross_margin=0.7,
                    operating_expenses=market_data.tam_usd * 0.005,
                    months=36
                )
                market_data.sources.append({
                    "type": "financial_model",
                    "data": model
                })
            except Exception as e:
                logger.warning(f"Financial model failed: {e}")
        
        market_data.sources = all_sources[:20]  # Limit sources
        market_data.confidence = min(len(all_sources) * 0.1, 1.0)
        
        return market_data
    
    async def _extract_market_data_from_result(
        self,
        result: Dict[str, Any],
        market_data: MarketData
    ) -> None:
        """Extract market data from search result."""
        text = result.get("snippet", "") + " " + result.get("title", "")
        
        # Extract dollar amounts
        dollar_pattern = r'\$?(\d+(?:\.\d+)?)\s*([BMK]?)'
        for match in re.finditer(dollar_pattern, text, re.IGNORECASE):
            value = float(match.group(1))
            unit = match.group(2).upper()
            
            multiplier = {"B": 1e9, "M": 1e6, "K": 1e3, "": 1}.get(unit, 1)
            total = value * multiplier
            
            # Heuristic: largest = TAM, medium = SAM, smallest = SOM
            if "tam" in text.lower() or "total addressable" in text.lower():
                market_data.tam_usd = max(market_data.tam_usd, total)
            elif "sam" in text.lower() or "serviceable addressable" in text.lower():
                market_data.sam_usd = max(market_data.sam_usd, total)
            elif "som" in text.lower() or "serviceable obtainable" in text.lower():
                market_data.som_usd = max(market_data.som_usd, total)
            else:
                # Assign based on magnitude
                if total > market_data.tam_usd:
                    market_data.tam_usd = total
                elif total > market_data.sam_usd:
                    market_data.sam_usd = total
                elif total > market_data.som_usd:
                    market_data.som_usd = total
        
        # Extract growth rates
        growth_pattern = r'(\d+(?:\.\d+)?)\s*%\s*(?:CAGR|growth|YoY|annual)'
        for match in re.finditer(growth_pattern, text, re.IGNORECASE):
            rate = float(match.group(1)) / 100
            if rate > market_data.market_growth_rate and rate < 1.0:
                market_data.market_growth_rate = rate
        
        # Extract maturity indicators
        if any(w in text.lower() for w in ["emerging", "nascent", "early stage"]):
            market_data.market_maturity = "emerging"
        elif any(w in text.lower() for w in ["growing", "rapid growth", "high growth"]):
            market_data.market_maturity = "growing"
        elif any(w in text.lower() for w in ["mature", "established", "saturated"]):
            market_data.market_maturity = "mature"
        elif any(w in text.lower() for w in ["declining", "shrinking", "mature"]):
            market_data.market_maturity = "declining"
    
    async def _identify_trends(self, keywords: List[str], depth: str) -> List[str]:
        """Identify market trends."""
        query = f"top trends {' '.join(keywords[:4])} 2024 2025 technology innovation"
        
        try:
            results = await self.web_search(query, num_results=10)
            
            # Extract trends using LLM
            prompt = f"""Extract the top 5-7 specific market trends from these search results for {' '.join(keywords[:3])}:

Results:
{json.dumps([{"title": r.get("title", ""), "snippet": r.get("snippet", "")} for r in results[:8]], indent=2)}

Return ONLY a JSON array of trend strings, each describing a specific trend."""
            
            trends = await self.complete_with_structured_output(
                prompt=prompt,
                schema={"type": "array", "items": {"type": "string"}}
            )
            
            if isinstance(trends, list):
                return trends[:7]
                
        except Exception as e:
            logger.warning(f"Trend identification failed: {e}")
        
        return []
    
    async def _find_competitors(
        self,
        idea: str,
        keywords: List[str],
        depth: str
    ) -> List[CompetitorInfo]:
        """Find and analyze competitors."""
        query = f"competitors {' '.join(keywords[:4])} startup companies funding"
        
        competitors = []
        
        try:
            results = await self.web_search(query, num_results=15)
            
            # Extract competitor names
            prompt = f"""Identify 5-10 specific competitor companies from these search results for: {idea}

Results:
{json.dumps([{"title": r.get("title", ""), "snippet": r.get("snippet", ""), "url": r.get("url", "")} for r in results[:12]], indent=2)}

Return ONLY a JSON array of competitor names."""
            
            comp_names = await self.complete_with_structured_output(
                prompt=prompt,
                schema={"type": "array", "items": {"type": "string"}}
            )
            
            if not isinstance(comp_names, list):
                comp_names = []
            
            # Research each competitor
            for name in comp_names[:8]:
                try:
                    comp_info = await self._research_competitor(name, idea)
                    competitors.append(comp_info)
                except Exception as e:
                    logger.warning(f"Failed to research competitor {name}: {e}")
                    
        except Exception as e:
            logger.warning(f"Competitor search failed: {e}")
        
        return competitors
    
    async def _research_competitor(self, name: str, idea: str) -> CompetitorInfo:
        """Research a specific competitor."""
        query = f"{name} company funding employees founded products"
        
        results = await self.web_search(query, num_results=5)
        
        # Use LLM to extract structured info
        prompt = f"""Extract structured information about competitor: {name}

Context: Startup idea is "{idea}"

Search results:
{json.dumps([{"title": r.get("title", ""), "snippet": r.get("snippet", "")} for r in results], indent=2)}

Return ONLY a JSON object with these fields:
{{
  "name": "{name}",
  "description": "brief description",
  "funding": "funding info or null",
  "employees": "number or null",
  "founded": "year or null",
  "website": "url or null",
  "key_products": ["product1", "product2"],
  "target_market": "target market or null",
  "business_model": "business model or null",
  "strengths": ["strength1", "strength2"],
  "weaknesses": ["weakness1", "weakness2"],
  "threat_level": "low|medium|high"
}}"""
        
        comp_data = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "funding": {"type": ["string", "null"]},
                    "employees": {"type": ["integer", "null"]},
                    "founded": {"type": ["integer", "null"]},
                    "website": {"type": ["string", "null"]},
                    "key_products": {"type": "array", "items": {"type": "string"}},
                    "target_market": {"type": ["string", "null"]},
                    "business_model": {"type": ["string", "null"]},
                    "strengths": {"type": "array", "items": {"type": "string"}},
                    "weaknesses": {"type": "array", "items": {"type": "string"}},
                    "threat_level": {"type": "string", "enum": ["low", "medium", "high"]}
                }
            }
        )
        
        return CompetitorInfo(
            name=comp_data.get("name", name),
            description=comp_data.get("description", ""),
            funding=comp_data.get("funding"),
            employees=comp_data.get("employees"),
            founded=comp_data.get("founded"),
            website=comp_data.get("website"),
            key_products=comp_data.get("key_products", []),
            target_market=comp_data.get("target_market"),
            business_model=comp_data.get("business_model"),
            strengths=comp_data.get("strengths", []),
            weaknesses=comp_data.get("weaknesses", []),
            threat_level=comp_data.get("threat_level", "medium")
        )
    
    async def _analyze_market_dynamics(
        self,
        market_data: MarketData,
        competitors: List[CompetitorInfo],
        trends: List[str]
    ) -> Dict[str, Any]:
        """Analyze market dynamics."""
        return {
            "competition_intensity": "high" if len(competitors) > 5 else "medium" if len(competitors) > 2 else "low",
            "market_concentration": "fragmented" if len(competitors) > 7 else "moderate" if len(competitors) > 3 else "concentrated",
            "innovation_pace": "fast" if market_data.market_maturity in ["emerging", "growing"] else "moderate",
            "barrier_strength": "high" if len(market_data.barriers_to_entry) > 3 else "medium" if len(market_data.barriers_to_entry) > 1 else "low",
            "trend_alignment": len(trends) / 7.0 if trends else 0,
        }
    
    async def _calculate_tam_sam_som(
        self,
        idea: str,
        market_data: MarketData,
        competitors: List[CompetitorInfo]
    ) -> MarketData:
        """Calculate TAM/SAM/SOM with reasoning."""
        
        # If we already have data from search, use it
        if market_data.tam_usd > 0 and market_data.sam_usd > 0 and market_data.som_usd > 0:
            market_data.methodology = "Derived from web search results and financial modeling"
            return market_data
        
        # Otherwise, estimate using LLM
        prompt = f"""Estimate TAM, SAM, SOM for this startup idea:

Idea: {idea}
Market Maturity: {market_data.market_maturity}
Growth Rate: {market_data.market_growth_rate:.1%}
Competitors Found: {len(competitors)}
Key Trends: {', '.join(market_data.top_trends[:3]) if market_data.top_trends else 'Unknown'}

Provide estimates in USD with clear methodology.
Return ONLY a JSON object:
{{
  "tam_usd": 1000000000,
  "sam_usd": 100000000,
  "som_usd": 10000000,
  "methodology": "explanation of calculation"
}}"""
        
        result = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "tam_usd": {"type": "number"},
                    "sam_usd": {"type": "number"},
                    "som_usd": {"type": "number"},
                    "methodology": {"type": "string"}
                }
            }
        )
        
        market_data.tam_usd = result.get("tam_usd", 0)
        market_data.sam_usd = result.get("sam_usd", 0)
        market_data.som_usd = result.get("som_usd", 0)
        market_data.methodology = result.get("methodology", "LLM estimation based on market characteristics")
        
        # Ensure SAM <= TAM, SOM <= SAM
        market_data.sam_usd = min(market_data.sam_usd, market_data.tam_usd)
        market_data.som_usd = min(market_data.som_usd, market_data.sam_usd)
        
        return market_data
    
    def _save_findings(self, result: Dict[str, Any]) -> None:
        """Save key findings to knowledge base."""
        if not self._session_id or not self._agent_id:
            return
            
        # Save market size
        md = result.get("market_data", {})
        self.save_research_finding(
            finding=f"TAM: ${md.get('tam_usd', 0):,.0f}, SAM: ${md.get('sam_usd', 0):,.0f}, SOM: ${md.get('som_usd', 0):,.0f}",
            source="market_research_agent",
            topic="market_size",
            confidence=result.get("confidence", 0.5),
            metadata={"growth_rate": md.get("market_growth_rate", 0)}
        )
        
        # Save trends
        for trend in result.get("top_trends", [])[:5]:
            self.save_research_finding(
                finding=trend,
                source="market_research_agent",
                topic="market_trends",
                confidence=0.7
            )
        
        # Save competitors
        for comp in result.get("competitors", [])[:5]:
            self.save_research_finding(
                finding=f"Competitor: {comp['name']} - {comp['description']}",
                source="market_research_agent",
                topic="competitors",
                confidence=0.6,
                metadata={"threat_level": comp.get("threat_level", "medium")}
            )


def create_market_research_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
) -> MarketResearchAgent:
    """Create a configured market research agent."""
    config = AgentConfig(
        role=AgentRole.RESEARCHER,
        name="market_research",
        system_prompt="""You are a Market Research Agent specializing in startup market analysis.
Your role is to calculate TAM/SAM/SOM, identify market trends, and map the competitive landscape.

Key responsibilities:
1. Calculate Total Addressable Market (TAM), Serviceable Addressable Market (SAM), Serviceable Obtainable Market (SOM)
2. Identify market growth rates, drivers, and barriers
3. Discover and analyze key trends shaping the market
4. Find and profile direct and indirect competitors
5. Assess market maturity and competitive dynamics

Methodology:
- Use web search for current market data, reports, and news
- Use financial calculator for modeling and validation
- Cross-reference multiple sources for accuracy
- Distinguish between facts and estimates
- Cite sources for all quantitative claims

Output format: Structured data with confidence scores and sources.""",
        task_type=TaskType.COMPLEX,
        temperature=0.4,
    )
    
    return MarketResearchAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client
    )