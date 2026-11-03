"""Source verification for claims - fetches sources and checks if claims are supported."""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import re
import aiohttp
from urllib.parse import urlparse

from state.manager import StateManager
from models.router import ModelRouter
from models.schemas import CompletionRequest, ProviderName, TaskType

logger = logging.getLogger(__name__)


class SourceAuthority(str, Enum):
    """Authority levels for sources."""
    OFFICIAL = "official"           # Government, regulatory bodies
    ACADEMIC = "academic"           # Peer-reviewed papers, universities
    REPUTABLE_NEWS = "reputable_news"  # Reuters, AP, Bloomberg, WSJ
    INDUSTRY_STANDARD = "industry_standard"  # Crunchbase, SEC filings, official docs
    TECH_BLOG = "tech_blog"         # Well-known tech blogs, company blogs
    COMMUNITY = "community"         # StackOverflow, Reddit, forums
    UNKNOWN = "unknown"             # Unverified sources


@dataclass
class Source:
    """Represents a source with metadata."""
    url: str
    title: str
    content: str
    authority: SourceAuthority = SourceAuthority.UNKNOWN
    domain: str = ""
    published_date: Optional[datetime] = None
    relevance_score: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VerificationResult:
    """Result of claim verification."""
    claim: str
    is_supported: bool
    confidence: float
    sources: List[Source]
    reasoning: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class SourceVerifier:
    """Verifies claims by fetching and analyzing sources."""
    
    # Authority domain mappings
    AUTHORITY_DOMAINS = {
        SourceAuthority.OFFICIAL: [
            "gov", "sec.gov", "federalreserve.gov", "whitehouse.gov",
            "europa.eu", "parliament.uk", "legislation.gov.uk"
        ],
        SourceAuthority.ACADEMIC: [
            "arxiv.org", "pubmed.ncbi.nlm.nih.gov", "scholar.google.com",
            "ieee.org", "acm.org", "springer.com", "elsevier.com",
            "nature.com", "science.org", "pnas.org"
        ],
        SourceAuthority.REPUTABLE_NEWS: [
            "reuters.com", "apnews.com", "bloomberg.com", "wsj.com",
            "ft.com", "nytimes.com", "washingtonpost.com", "theguardian.com",
            "economist.com", "bbc.com", "cnn.com"
        ],
        SourceAuthority.INDUSTRY_STANDARD: [
            "crunchbase.com", "sec.gov", "pitchbook.com", "cbinsights.com",
            "developer.apple.com", "developers.google.com", "aws.amazon.com",
            "docs.microsoft.com", "cloud.google.com", "kubernetes.io"
        ],
        SourceAuthority.TECH_BLOG: [
            "techcrunch.com", "theverge.com", "arsTechnica.com", "wired.com",
            "engadget.com", "gizmodo.com", "venturebeat.com", "zdnet.com",
            "infoworld.com", "computerworld.com", "martinfowler.com"
        ],
    }
    
    def __init__(
        self,
        state_manager: StateManager,
        model_router: ModelRouter,
        config: Optional[Dict[str, Any]] = None
    ):
        self.state_manager = state_manager
        self.model_router = model_router
        self.config = config or {}
        self.session = None
        
    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=self.config.get("timeout", 30))
        self.session = aiohttp.ClientSession(timeout=timeout)
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
            
    def _get_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            return urlparse(url).netloc.lower().replace("www.", "")
        except Exception:
            return ""
            
    def _determine_authority(self, domain: str) -> SourceAuthority:
        """Determine source authority based on domain."""
        for authority, domains in self.AUTHORITY_DOMAINS.items():
            for d in domains:
                if d in domain:
                    return authority
        return SourceAuthority.UNKNOWN
        
    async def _fetch_source(self, url: str) -> Optional[Source]:
        """Fetch content from a source URL."""
        if not self.session:
            return None
            
        try:
            async with self.session.get(url) as response:
                if response.status != 200:
                    return None
                    
                content = await response.text()
                domain = self._get_domain(url)
                authority = self._determine_authority(domain)
                
                # Extract title from HTML
                title_match = re.search(r"<title>([^<]+)</title>", content, re.IGNORECASE)
                title = title_match.group(1) if title_match else url
                
                # Clean content - extract text from HTML
                text_content = re.sub(r"<[^>]+>", " ", content)
                text_content = re.sub(r"\s+", " ", text_content).strip()
                
                return Source(
                    url=url,
                    title=title[:200],
                    content=text_content[:5000],  # Limit content size
                    authority=authority,
                    domain=domain,
                    metadata={"fetched_at": datetime.utcnow().isoformat()}
                )
        except Exception as e:
            logger.warning(f"Failed to fetch {url}: {e}")
            return None
            
    async def _search_web(self, query: str, max_results: int = 5) -> List[Source]:
        """Search for sources using web search (placeholder - would integrate with search API)."""
        # This would integrate with a real search API like Google, Bing, or SerpAPI
        # For now, return empty list - the model router will generate sources
        return []
        
    async def _generate_sources_with_model(self, claim: str, max_sources: int = 3) -> List[Source]:
        """Use model to generate relevant sources for a claim."""
        prompt = f"""Given this claim: "{claim}"

Find {max_sources} credible sources that would verify or refute this claim. 
Return a JSON array of sources with: url, title, and brief summary of why it's relevant.
Focus on authoritative sources: government sites, academic papers, reputable news, official documentation.

Example format:
[
  {{"url": "https://example.com", "title": "Example Title", "summary": "Why this source is relevant"}}
]"""
        
        request = CompletionRequest(
            prompt=prompt,
            task_type=TaskType.REASONING,
            temperature=0.3,
            max_tokens=1000
        )
        
        try:
            response = await self.model_router.complete(request)
            import json
            sources_data = json.loads(response.content)
            
            sources = []
            for s in sources_data[:max_sources]:
                source = Source(
                    url=s.get("url", ""),
                    title=s.get("title", ""),
                    content=s.get("summary", ""),
                    authority=self._determine_authority(self._get_domain(s.get("url", ""))),
                    domain=self._get_domain(s.get("url", "")),
                    metadata={"generated_by_model": True}
                )
                sources.append(source)
            return sources
        except Exception as e:
            logger.error(f"Model source generation failed: {e}")
            return []
            
    async def verify_claim(
        self,
        claim: str,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        max_sources: int = 5
    ) -> VerificationResult:
        """Verify a claim by checking sources."""
        logger.info(f"Verifying claim: {claim[:100]}...")
        
        # Generate potential sources using model
        sources = await self._generate_sources_with_model(claim, max_sources)
        
        # Fetch actual content for each source
        fetched_sources = []
        for source in sources:
            if source.url:
                fetched = await self._fetch_source(source.url)
                if fetched:
                    fetched_sources.append(fetched)
                else:
                    fetched_sources.append(source)
                    
        if not fetched_sources:
            return VerificationResult(
                claim=claim,
                is_supported=False,
                confidence=0.0,
                sources=[],
                reasoning="No sources found to verify claim"
            )
            
        # Use model to evaluate if sources support the claim
        sources_text = "\n\n".join([
            f"Source {i+1} ({s.authority.value}): {s.title}\nURL: {s.url}\nContent: {s.content[:1000]}"
            for i, s in enumerate(fetched_sources)
        ])
        
        eval_prompt = f"""Claim: "{claim}"

Sources:
{sources_text}

Evaluate whether the sources support the claim. Consider:
1. Do the sources directly confirm or refute the claim?
2. Are the sources authoritative and credible?
3. Is there consensus across multiple sources?

Return JSON:
{{
  "is_supported": true/false,
  "confidence": 0.0-1.0,
  "reasoning": "Detailed explanation"
}}"""
        
        eval_request = CompletionRequest(
            prompt=eval_prompt,
            task_type=TaskType.REASONING,
            temperature=0.2,
            max_tokens=800
        )
        
        try:
            eval_response = await self.model_router.complete(eval_request)
            import json
            eval_result = json.loads(eval_response.content)
            
            # Calculate relevance scores
            for s in fetched_sources:
                s.relevance_score = self._calculate_relevance(claim, s.content)
                
            result = VerificationResult(
                claim=claim,
                is_supported=eval_result.get("is_supported", False),
                confidence=eval_result.get("confidence", 0.5),
                sources=fetched_sources,
                reasoning=eval_result.get("reasoning", ""),
                metadata={
                    "source_count": len(fetched_sources),
                    "authorities": [s.authority.value for s in fetched_sources]
                }
            )
            
            # Log to state manager
            if session_id:
                self.state_manager.log_token_usage(
                    model=eval_response.model,
                    provider=eval_response.provider.value,
                    operation="source_verification",
                    prompt_tokens=eval_response.usage.get("prompt_tokens", 0) if eval_response.usage else 0,
                    completion_tokens=eval_response.usage.get("completion_tokens", 0) if eval_response.usage else 0,
                    total_tokens=eval_response.usage.get("total_tokens", 0) if eval_response.usage else 0,
                    cost_usd=0.0,  # Would calculate from provider pricing
                    session_id=session_id,
                    agent_id=agent_id,
                    metadata={"claim": claim[:200]}
                )
                
            return result
            
        except Exception as e:
            logger.error(f"Claim verification failed: {e}")
            return VerificationResult(
                claim=claim,
                is_supported=False,
                confidence=0.0,
                sources=fetched_sources,
                reasoning=f"Verification failed: {str(e)}"
            )
            
    def _calculate_relevance(self, claim: str, source_content: str) -> float:
        """Calculate relevance score between claim and source content."""
        # Simple keyword overlap - in production would use embeddings
        claim_words = set(claim.lower().split())
        source_words = set(source_content.lower().split())
        
        if not claim_words:
            return 0.0
            
        overlap = claim_words.intersection(source_words)
        return len(overlap) / len(claim_words)
        
    async def verify_multiple_claims(
        self,
        claims: List[str],
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        max_sources: int = 5
    ) -> List[VerificationResult]:
        """Verify multiple claims in parallel."""
        tasks = [self.verify_claim(claim, session_id, agent_id, max_sources) for claim in claims]
        return await asyncio.gather(*tasks)