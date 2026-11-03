"""Pain Point Validator Agent - Validates problem-solution fit.

Searches Reddit, Hacker News, competitor reviews, simulates user interviews,
and detects willingness-to-pay signals.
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
class PainPointEvidence:
    """Evidence for a pain point."""
    source: str  # reddit, hn, review, interview, tweet, forum
    url: Optional[str]
    excerpt: str
    pain_keywords: List[str]
    severity_indicators: List[str]
    wtp_signals: List[str]
    author_context: Optional[str] = None
    engagement: int = 0  # upvotes, comments, etc.
    date: Optional[str] = None
    relevance_score: float = 0.0


@dataclass
class SimulatedInterview:
    """Simulated user interview result."""
    persona: str
    pain_points: List[str]
    current_solutions: List[str]
    willingness_to_pay: Optional[str]
    price_sensitivity: str  # low, medium, high
    urgency: str  # low, medium, high, critical
    quotes: List[str]
    confidence: float


class PainPointValidatorAgent(BaseAgent):
    """Agent for validating pain points and willingness to pay."""
    
    PAIN_KEYWORDS = [
        "frustrated", "annoying", "painful", "difficult", "hard", "impossible",
        "waste", "slow", "broken", "doesn't work", "hate", "sucks", "terrible",
        "expensive", "overpriced", "rip off", "scam", "manual", "tedious",
        "time-consuming", "error-prone", "unreliable", "buggy", "crash",
        "wish there was", "need a better", "looking for", "any alternative",
        "workaround", "hack", "kludge", "band-aid", "duct tape"
    ]
    
    WTP_KEYWORDS = [
        "would pay", "would buy", "pay for", "worth paying", "gladly pay",
        "happy to pay", "worth it", "no-brainer", "easy decision",
        "budget for", "allocate", "invest in", "subscribe to",
        "premium", "pro version", "enterprise", "team plan",
        "how much", "pricing", "cost", "affordable", "reasonable price"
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
        """Execute pain point validation."""
        idea = context.input_data.get("idea", "")
        depth = context.input_data.get("depth", "mvp")
        focus_areas = context.input_data.get("focus_areas", [])
        
        logger.info(f"Starting pain point validation for: {idea}")
        
        # 1. Extract problem keywords from idea
        problem_keywords = await self._extract_problem_keywords(idea)
        
        # 2. Search Reddit for pain points
        reddit_evidence = await self._search_reddit(problem_keywords, idea, depth)
        
        # 3. Search Hacker News
        hn_evidence = await self._search_hacker_news(problem_keywords, idea, depth)
        
        # 4. Search competitor reviews
        review_evidence = await self._search_competitor_reviews(idea, depth)
        
        # 5. Simulate user interviews
        interviews = await self._simulate_interviews(idea, problem_keywords, depth)
        
        # 6. Aggregate and score
        all_evidence = reddit_evidence + hn_evidence + review_evidence
        pain_score, wtp_score, top_pains = self._calculate_scores(all_evidence, interviews)
        
        # Compile results
        result = {
            "idea": idea,
            "problem_keywords": problem_keywords,
            "evidence": [
                {
                    "source": e.source,
                    "url": e.url,
                    "excerpt": e.excerpt[:300],
                    "pain_keywords": e.pain_keywords,
                    "severity_indicators": e.severity_indicators,
                    "wtp_signals": e.wtp_signals,
                    "engagement": e.engagement,
                    "relevance_score": e.relevance_score,
                }
                for e in all_evidence
            ],
            "interviews": [
                {
                    "persona": i.persona,
                    "pain_points": i.pain_points,
                    "current_solutions": i.current_solutions,
                    "willingness_to_pay": i.willingness_to_pay,
                    "price_sensitivity": i.price_sensitivity,
                    "urgency": i.urgency,
                    "quotes": i.quotes,
                    "confidence": i.confidence,
                }
                for i in interviews
            ],
            "pain_score": pain_score,
            "wtp_signals": wtp_score,
            "evidence_count": len(all_evidence),
            "top_pain_points": top_pains,
            "severity_distribution": self._get_severity_distribution(all_evidence),
            "source_distribution": self._get_source_distribution(all_evidence),
            "completed_at": datetime.utcnow().isoformat(),
        }
        
        # Save findings
        self._save_findings(result)
        
        return {"output": result}
    
    async def validate_output(self, output: Dict[str, Any]) -> AuditResult:
        """Validate pain point validation output."""
        validation_output = output.get("output", {})
        
        summary = f"""
        Pain Point Validation for: {validation_output.get('idea', 'Unknown')}
        Pain Score: {validation_output.get('pain_score', 0):.1f}/10
        WTP Signals: {validation_output.get('wtp_signals', 0)}
        Evidence Count: {validation_output.get('evidence_count', 0)}
        Interviews Simulated: {len(validation_output.get('interviews', []))}
        Top Pain Points: {', '.join(validation_output.get('top_pain_points', [])[:3])}
        """
        
        return await self.audit_output(
            prompt=f"Pain point validation for startup idea",
            output=summary,
            task_id=self.task_id
        )
    
    async def _extract_problem_keywords(self, idea: str) -> List[str]:
        """Extract problem-focused keywords from idea."""
        prompt = f"""Extract 5-7 specific problem/pain point keywords for searching discussions about this startup idea:

Idea: {idea}

Focus on: problems users have, frustrations, tasks they struggle with, things they complain about.
Return ONLY a JSON array of strings."""
        
        response = await self.complete_with_structured_output(
            prompt=prompt,
            schema={"type": "array", "items": {"type": "string"}}
        )
        
        if isinstance(response, list):
            return response[:7]
        
        # Fallback
        words = re.findall(r'\b[a-zA-Z]{4,}\b', idea.lower())
        problem_words = [w for w in words if w in [
            'problem', 'issue', 'pain', 'difficult', 'hard', 'slow', 'manual',
            'automate', 'improve', 'better', 'faster', 'easier', 'solve', 'fix'
        ]]
        return list(set(problem_words))[:5] or ["problem", "pain point", "frustration", "inefficient", "manual"]
    
    async def _search_reddit(
        self,
        keywords: List[str],
        idea: str,
        depth: str
    ) -> List[PainPointEvidence]:
        """Search Reddit for pain point discussions."""
        evidence = []
        
        # Build search queries
        queries = [
            f"site:reddit.com {' '.join(keywords[:3])} problem frustrated",
            f"site:reddit.com {' '.join(keywords[:3])} 'would pay' OR 'worth paying'",
            f"site:reddit.com r/startups OR r/SaaS OR r/entrepreneur {' '.join(keywords[:2])}",
        ]
        
        for query in queries:
            try:
                results = await self.web_search(query, num_results=8)
                
                for result in results:
                    ev = await self._process_reddit_result(result, idea)
                    if ev and ev.relevance_score > 0.3:
                        evidence.append(ev)
                        
            except Exception as e:
                logger.warning(f"Reddit search failed: {e}")
        
        return evidence[:15]  # Limit
    
    async def _process_reddit_result(
        self,
        result: Dict[str, Any],
        idea: str
    ) -> Optional[PainPointEvidence]:
        """Process a Reddit search result."""
        text = result.get("snippet", "") + " " + result.get("title", "")
        url = result.get("url", "")
        
        # Score relevance
        relevance = self._calculate_relevance(text, idea)
        if relevance < 0.3:
            return None
        
        # Extract pain keywords found
        found_pain = [kw for kw in self.PAIN_KEYWORDS if kw.lower() in text.lower()]
        found_wtp = [kw for kw in self.WTP_KEYWORDS if kw.lower() in text.lower()]
        
        # Extract severity indicators
        severity = []
        if any(w in text.lower() for w in ["daily", "every day", "constantly", "always"]):
            severity.append("frequent")
        if any(w in text.lower() for w in ["hours", "days", "weeks", "months"]):
            severity.append("time-consuming")
        if any(w in text.lower() for w in ["money", "cost", "expensive", "budget"]):
            severity.append("costly")
        if any(w in text.lower() for w in ["team", "company", "organization", "enterprise"]):
            severity.append("organizational")
        
        return PainPointEvidence(
            source="reddit",
            url=url,
            excerpt=text[:500],
            pain_keywords=found_pain,
            severity_indicators=severity,
            wtp_signals=found_wtp,
            engagement=result.get("score", 0) or result.get("upvotes", 0),
            relevance_score=relevance
        )
    
    async def _search_hacker_news(
        self,
        keywords: List[str],
        idea: str,
        depth: str
    ) -> List[PainPointEvidence]:
        """Search Hacker News for pain point discussions."""
        evidence = []
        
        queries = [
            f"site:news.ycombinator.com {' '.join(keywords[:3])}",
            f"site:news.ycombinator.com Ask HN {' '.join(keywords[:2])}",
        ]
        
        for query in queries:
            try:
                results = await self.web_search(query, num_results=8)
                
                for result in results:
                    ev = await self._process_hn_result(result, idea)
                    if ev and ev.relevance_score > 0.3:
                        evidence.append(ev)
                        
            except Exception as e:
                logger.warning(f"HN search failed: {e}")
        
        return evidence[:10]
    
    async def _process_hn_result(
        self,
        result: Dict[str, Any],
        idea: str
    ) -> Optional[PainPointEvidence]:
        """Process a Hacker News result."""
        text = result.get("snippet", "") + " " + result.get("title", "")
        url = result.get("url", "")
        
        relevance = self._calculate_relevance(text, idea)
        if relevance < 0.3:
            return None
        
        found_pain = [kw for kw in self.PAIN_KEYWORDS if kw.lower() in text.lower()]
        found_wtp = [kw for kw in self.WTP_KEYWORDS if kw.lower() in text.lower()]
        
        return PainPointEvidence(
            source="hacker_news",
            url=url,
            excerpt=text[:500],
            pain_keywords=found_pain,
            severity_indicators=["technical"] if "technical" in text.lower() or "engineering" in text.lower() else [],
            wtp_signals=found_wtp,
            engagement=result.get("points", 0),
            relevance_score=relevance
        )
    
    async def _search_competitor_reviews(
        self,
        idea: str,
        depth: str
    ) -> List[PainPointEvidence]:
        """Search for competitor product reviews."""
        evidence = []
        
        # Get competitors from market research if available
        competitors = await self._get_known_competitors(idea)
        
        for comp in competitors[:5]:
            query = f'"{comp}" review complaints problems "doesn\'t work" OR "frustrated" OR "disappointed"'
            
            try:
                results = await self.web_search(query, num_results=5)
                
                for result in results:
                    ev = await self._process_review_result(result, comp, idea)
                    if ev and ev.relevance_score > 0.3:
                        evidence.append(ev)
                        
            except Exception as e:
                logger.warning(f"Review search failed for {comp}: {e}")
        
        return evidence[:10]
    
    async def _get_known_competitors(self, idea: str) -> List[str]:
        """Get known competitors from previous research or quick search."""
        # Try to get from state manager
        if self._session_id and self._agent_id:
            findings = self.state_manager.search_session_knowledge(
                query="competitor",
                session_id=self._session_id,
                n_results=10
            )
            competitors = []
            for f in findings:
                if "competitor" in f.metadata.get("topic", ""):
                    content = f.content
                    if "Competitor:" in content:
                        name = content.split("Competitor:")[1].split("-")[0].strip()
                        competitors.append(name)
            if competitors:
                return competitors[:5]
        
        # Quick search
        try:
            results = await self.web_search(f"top competitors {idea} alternatives", num_results=5)
            prompt = f"""Extract competitor product names from these results for: {idea}
            
Results: {json.dumps([{"title": r.get("title", ""), "snippet": r.get("snippet", "")} for r in results], indent=2)}

Return ONLY a JSON array of competitor product/company names."""
            
            comps = await self.complete_with_structured_output(
                prompt=prompt,
                schema={"type": "array", "items": {"type": "string"}}
            )
            
            if isinstance(comps, list):
                return comps[:5]
        except Exception:
            pass
        
        return []
    
    async def _process_review_result(
        self,
        result: Dict[str, Any],
        competitor: str,
        idea: str
    ) -> Optional[PainPointEvidence]:
        """Process a competitor review result."""
        text = result.get("snippet", "") + " " + result.get("title", "")
        url = result.get("url", "")
        
        relevance = self._calculate_relevance(text, idea)
        if relevance < 0.3:
            return None
        
        found_pain = [kw for kw in self.PAIN_KEYWORDS if kw.lower() in text.lower()]
        found_wtp = [kw for kw in self.WTP_KEYWORDS if kw.lower() in text.lower()]
        
        return PainPointEvidence(
            source="competitor_review",
            url=url,
            excerpt=text[:500],
            pain_keywords=found_pain,
            severity_indicators=["product_gap"] if "missing" in text.lower() or "lack" in text.lower() else [],
            wtp_signals=found_wtp,
            author_context=f"Review of {competitor}",
            engagement=1,
            relevance_score=relevance
        )
    
    async def _simulate_interviews(
        self,
        idea: str,
        problem_keywords: List[str],
        depth: str
    ) -> List[SimulatedInterview]:
        """Simulate user interviews with different personas."""
        
        personas = [
            "Early-stage startup founder (technical)",
            "Non-technical small business owner",
            "Enterprise engineering manager",
            "Freelance developer/consultant",
            "Product manager at mid-size company",
        ]
        
        if depth == "mvp":
            personas = personas[:3]
        elif depth == "standard":
            personas = personas[:4]
        
        interviews = []
        
        for persona in personas:
            try:
                interview = await self._simulate_single_interview(idea, problem_keywords, persona)
                interviews.append(interview)
            except Exception as e:
                logger.warning(f"Interview simulation failed for {persona}: {e}")
        
        return interviews
    
    async def _simulate_single_interview(
        self,
        idea: str,
        problem_keywords: List[str],
        persona: str
    ) -> SimulatedInterview:
        """Simulate a single user interview."""
        prompt = f"""Simulate a user interview for this startup idea:

Idea: {idea}
Problem keywords: {', '.join(problem_keywords)}
Persona: {persona}

Conduct a realistic interview. The interviewee should:
1. Describe their current workflow/pain points
2. Mention current solutions they use (or workarounds)
3. Express willingness to pay (or not) with reasoning
4. Give specific quotes they might say

Return ONLY a JSON object:
{{
  "persona": "{persona}",
  "pain_points": ["pain1", "pain2", "pain3"],
  "current_solutions": ["solution1", "solution2"],
  "willingness_to_pay": "specific statement or null",
  "price_sensitivity": "low|medium|high",
  "urgency": "low|medium|high|critical",
  "quotes": ["quote1", "quote2"],
  "confidence": 0.7
}}"""
        
        result = await self.complete_with_structured_output(
            prompt=prompt,
            schema={
                "type": "object",
                "properties": {
                    "persona": {"type": "string"},
                    "pain_points": {"type": "array", "items": {"type": "string"}},
                    "current_solutions": {"type": "array", "items": {"type": "string"}},
                    "willingness_to_pay": {"type": ["string", "null"]},
                    "price_sensitivity": {"type": "string", "enum": ["low", "medium", "high"]},
                    "urgency": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                    "quotes": {"type": "array", "items": {"type": "string"}},
                    "confidence": {"type": "number"}
                }
            }
        )
        
        return SimulatedInterview(
            persona=result.get("persona", persona),
            pain_points=result.get("pain_points", []),
            current_solutions=result.get("current_solutions", []),
            willingness_to_pay=result.get("willingness_to_pay"),
            price_sensitivity=result.get("price_sensitivity", "medium"),
            urgency=result.get("urgency", "medium"),
            quotes=result.get("quotes", []),
            confidence=result.get("confidence", 0.6)
        )
    
    def _calculate_relevance(self, text: str, idea: str) -> float:
        """Calculate relevance of text to idea."""
        idea_words = set(re.findall(r'\b[a-zA-Z]{4,}\b', idea.lower()))
        text_words = set(re.findall(r'\b[a-zA-Z]{4,}\b', text.lower()))
        
        if not idea_words:
            return 0.0
        
        overlap = len(idea_words & text_words)
        return min(overlap / len(idea_words), 1.0)
    
    def _calculate_scores(
        self,
        evidence: List[PainPointEvidence],
        interviews: List[SimulatedInterview]
    ) -> tuple[float, int, List[str]]:
        """Calculate pain score, WTP signals, and top pain points."""
        
        # Pain score (0-10)
        pain_score = 0.0
        
        # Evidence-based scoring
        for ev in evidence:
            # Base score from pain keywords
            pain_score += len(ev.pain_keywords) * 0.3
            
            # Severity bonuses
            if "frequent" in ev.severity_indicators:
                pain_score += 0.5
            if "time-consuming" in ev.severity_indicators:
                pain_score += 0.5
            if "costly" in ev.severity_indicators:
                pain_score += 0.5
            if "organizational" in ev.severity_indicators:
                pain_score += 0.8
            
            # Engagement bonus
            pain_score += min(ev.engagement * 0.01, 0.5)
            
            # Relevance weight
            pain_score *= ev.relevance_score
        
        # Interview-based scoring
        for interview in interviews:
            pain_score += len(interview.pain_points) * 0.5
            urgency_map = {"critical": 1.0, "high": 0.7, "medium": 0.4, "low": 0.2}
            pain_score += urgency_map.get(interview.urgency, 0.3) * interview.confidence
        
        # Normalize to 0-10
        pain_score = min(pain_score, 10.0)
        
        # WTP signals
        wtp_signals = 0
        for ev in evidence:
            wtp_signals += len(ev.wtp_signals)
        for interview in interviews:
            if interview.willingness_to_pay:
                wtp_signals += 1
            if interview.price_sensitivity == "low":
                wtp_signals += 1
        
        # Top pain points
        pain_frequency = {}
        for ev in evidence:
            for kw in ev.pain_keywords:
                pain_frequency[kw] = pain_frequency.get(kw, 0) + 1
        for interview in interviews:
            for pain in interview.pain_points:
                pain_frequency[pain] = pain_frequency.get(pain, 0) + 1
        
        top_pains = sorted(pain_frequency.keys(), key=lambda k: pain_frequency[k], reverse=True)[:5]
        
        return pain_score, wtp_signals, top_pains
    
    def _get_severity_distribution(self, evidence: List[PainPointEvidence]) -> Dict[str, int]:
        """Get distribution of severity indicators."""
        dist = {}
        for ev in evidence:
            for sev in ev.severity_indicators:
                dist[sev] = dist.get(sev, 0) + 1
        return dist
    
    def _get_source_distribution(self, evidence: List[PainPointEvidence]) -> Dict[str, int]:
        """Get distribution of evidence sources."""
        dist = {}
        for ev in evidence:
            dist[ev.source] = dist.get(ev.source, 0) + 1
        return dist
    
    def _save_findings(self, result: Dict[str, Any]) -> None:
        """Save key findings to knowledge base."""
        if not self._session_id or not self._agent_id:
            return
        
        # Save pain score
        self.save_research_finding(
            finding=f"Pain Score: {result.get('pain_score', 0):.1f}/10, WTP Signals: {result.get('wtp_signals', 0)}",
            source="pain_point_validator",
            topic="pain_validation",
            confidence=min(result.get('evidence_count', 0) * 0.1, 1.0),
            metadata={"evidence_count": result.get('evidence_count', 0)}
        )
        
        # Save top pain points
        for pain in result.get("top_pain_points", [])[:5]:
            self.save_research_finding(
                finding=pain,
                source="pain_point_validator",
                topic="pain_points",
                confidence=0.7
            )
        
        # Save interview insights
        for interview in result.get("interviews", []):
            if interview.get("willingness_to_pay"):
                self.save_research_finding(
                    finding=f"{interview['persona']}: {interview['willingness_to_pay']}",
                    source="pain_point_validator",
                    topic="wtp_signals",
                    confidence=interview.get("confidence", 0.6)
                )


def create_pain_point_validator_agent(
    state_manager: StateManager,
    model_router: ModelRouter,
    audit_manager: AuditManager,
    mcp_client: Optional[AgentMCPClient] = None,
) -> PainPointValidatorAgent:
    """Create a configured pain point validator agent."""
    config = AgentConfig(
        role=AgentRole.RESEARCHER,
        name="pain_point_validator",
        system_prompt="""You are a Pain Point Validator Agent specializing in problem-solution fit validation.
Your role is to find real evidence that people experience the problem and are willing to pay for a solution.

Key responsibilities:
1. Search Reddit, Hacker News, and forums for authentic user complaints
2. Analyze competitor reviews for gaps and frustrations
3. Simulate user interviews across different personas
4. Detect willingness-to-pay (WTP) signals
5. Calculate pain severity scores

Methodology:
- Prioritize authentic user voices over marketing content
- Look for specific, concrete pain descriptions (not vague complaints)
- Weight evidence by engagement (upvotes, comments) and recency
- Identify WTP signals: explicit statements, price discussions, budget mentions
- Simulate diverse personas for comprehensive coverage

Red flags to watch for:
- Solutions in search of problems
- Pain points that are actually feature requests
- Low urgency / "nice to have" problems
- No evidence of current spending on alternatives

Output: Structured evidence with scores, sources, and confidence.""",
        task_type=TaskType.COMPLEX,
        temperature=0.5,
    )
    
    return PainPointValidatorAgent(
        config=config,
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client
    )