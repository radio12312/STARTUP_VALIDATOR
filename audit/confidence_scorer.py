"""Multi-factor confidence scoring for agent outputs."""

import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import math

from state.manager import StateManager
from audit.source_verifier import SourceVerifier, VerificationResult, SourceAuthority

logger = logging.getLogger(__name__)


class ConfidenceFactor(str, Enum):
    """Factors that contribute to confidence score."""
    SOURCE_AUTHORITY = "source_authority"
    SOURCE_RECENCY = "source_recency"
    CORROBORATION_COUNT = "corroboration_count"
    CLAIM_SPECIFICITY = "claim_specificity"
    MODEL_CONSISTENCY = "model_consistency"
    AGENT_TRACK_RECORD = "agent_track_record"


# Default weights for each factor (sum = 1.0)
DEFAULT_WEIGHTS = {
    ConfidenceFactor.SOURCE_AUTHORITY: 0.25,
    ConfidenceFactor.SOURCE_RECENCY: 0.15,
    ConfidenceFactor.CORROBORATION_COUNT: 0.20,
    ConfidenceFactor.CLAIM_SPECIFICITY: 0.15,
    ConfidenceFactor.MODEL_CONSISTENCY: 0.15,
    ConfidenceFactor.AGENT_TRACK_RECORD: 0.10,
}


@dataclass
class FactorScore:
    """Score for a single confidence factor."""
    factor: ConfidenceFactor
    score: float  # 0-1
    weight: float
    weighted_score: float
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConfidenceResult:
    """Complete confidence scoring result."""
    overall_score: float  # 0-1
    factor_scores: List[FactorScore]
    tier: str  # "high", "medium", "low", "very_low"
    claims_analyzed: int
    metadata: Dict[str, Any] = field(default_factory=dict)


class ConfidenceScorer:
    """Scores confidence in agent outputs using multiple factors."""
    
    def __init__(
        self,
        state_manager: StateManager,
        source_verifier: SourceVerifier,
        config: Optional[Dict[str, Any]] = None
    ):
        self.state_manager = state_manager
        self.source_verifier = source_verifier
        self.config = config or {}
        self.weights = {**DEFAULT_WEIGHTS, **self.config.get("weights", {})}
        
        # Authority scoring
        self.authority_scores = {
            SourceAuthority.OFFICIAL: 1.0,
            SourceAuthority.ACADEMIC: 0.9,
            SourceAuthority.REPUTABLE_NEWS: 0.85,
            SourceAuthority.INDUSTRY_STANDARD: 0.8,
            SourceAuthority.TECH_BLOG: 0.6,
            SourceAuthority.COMMUNITY: 0.4,
            SourceAuthority.UNKNOWN: 0.2,
        }
        
        # Recency decay (days)
        self.recency_half_life = self.config.get("recency_half_life_days", 365)
        
    def _score_source_authority(self, sources: List[Any]) -> FactorScore:
        """Score based on authority of sources."""
        if not sources:
            return FactorScore(
                factor=ConfidenceFactor.SOURCE_AUTHORITY,
                score=0.0,
                weight=self.weights[ConfidenceFactor.SOURCE_AUTHORITY],
                weighted_score=0.0,
                details={"reason": "No sources provided"}
            )
            
        # Get max authority score across sources
        max_authority = max(
            self.authority_scores.get(getattr(s, 'authority', SourceAuthority.UNKNOWN), 0.2)
            for s in sources
        )
        
        # Also consider average
        avg_authority = sum(
            self.authority_scores.get(getattr(s, 'authority', SourceAuthority.UNKNOWN), 0.2)
            for s in sources
        ) / len(sources)
        
        # Weighted: 70% max, 30% avg
        score = 0.7 * max_authority + 0.3 * avg_authority
        
        return FactorScore(
            factor=ConfidenceFactor.SOURCE_AUTHORITY,
            score=score,
            weight=self.weights[ConfidenceFactor.SOURCE_AUTHORITY],
            weighted_score=score * self.weights[ConfidenceFactor.SOURCE_AUTHORITY],
            details={
                "max_authority": max_authority,
                "avg_authority": avg_authority,
                "source_count": len(sources),
                "authorities": [getattr(s, 'authority', SourceAuthority.UNKNOWN).value for s in sources]
            }
        )
        
    def _score_source_recency(self, sources: List[Any]) -> FactorScore:
        """Score based on recency of sources."""
        if not sources:
            return FactorScore(
                factor=ConfidenceFactor.SOURCE_RECENCY,
                score=0.5,  # Neutral if no sources
                weight=self.weights[ConfidenceFactor.SOURCE_RECENCY],
                weighted_score=0.5 * self.weights[ConfidenceFactor.SOURCE_RECENCY],
                details={"reason": "No sources provided"}
            )
            
        now = datetime.utcnow()
        recency_scores = []
        
        for s in sources:
            pub_date = getattr(s, 'published_date', None)
            if pub_date and isinstance(pub_date, datetime):
                days_old = (now - pub_date).days
                # Exponential decay
                score = math.exp(-days_old / self.recency_half_life)
                recency_scores.append(score)
            else:
                # No date - assume moderate recency
                recency_scores.append(0.5)
                
        avg_recency = sum(recency_scores) / len(recency_scores) if recency_scores else 0.5
        
        return FactorScore(
            factor=ConfidenceFactor.SOURCE_RECENCY,
            score=avg_recency,
            weight=self.weights[ConfidenceFactor.SOURCE_RECENCY],
            weighted_score=avg_recency * self.weights[ConfidenceFactor.SOURCE_RECENCY],
            details={
                "avg_recency_score": avg_recency,
                "individual_scores": recency_scores,
                "half_life_days": self.recency_half_life
            }
        )
        
    def _score_corroboration(self, verification_results: List[VerificationResult]) -> FactorScore:
        """Score based on number of corroborating sources."""
        if not verification_results:
            return FactorScore(
                factor=ConfidenceFactor.CORROBORATION_COUNT,
                score=0.0,
                weight=self.weights[ConfidenceFactor.CORROBORATION_COUNT],
                weighted_score=0.0,
                details={"reason": "No verification results"}
            )
            
        # Count supported claims
        supported = sum(1 for v in verification_results if v.is_supported)
        total = len(verification_results)
        support_ratio = supported / total if total > 0 else 0
        
        # Count unique sources across all verifications
        all_sources = []
        for v in verification_results:
            all_sources.extend(v.sources)
            
        unique_domains = set(s.domain for s in all_sources if s.domain)
        source_diversity = min(len(unique_domains) / 5.0, 1.0)  # Cap at 5 domains
        
        # Combined score: support ratio + source diversity
        score = 0.7 * support_ratio + 0.3 * source_diversity
        
        return FactorScore(
            factor=ConfidenceFactor.CORROBORATION_COUNT,
            score=score,
            weight=self.weights[ConfidenceFactor.CORROBORATION_COUNT],
            weighted_score=score * self.weights[ConfidenceFactor.CORROBORATION_COUNT],
            details={
                "supported_claims": supported,
                "total_claims": total,
                "support_ratio": support_ratio,
                "unique_domains": len(unique_domains),
                "source_diversity": source_diversity
            }
        )
        
    def _score_claim_specificity(self, claims: List[str]) -> FactorScore:
        """Score based on specificity of claims (specific claims are more verifiable)."""
        if not claims:
            return FactorScore(
                factor=ConfidenceFactor.CLAIM_SPECIFICITY,
                score=0.5,
                weight=self.weights[ConfidenceFactor.CLAIM_SPECIFICITY],
                weighted_score=0.5 * self.weights[ConfidenceFactor.CLAIM_SPECIFICITY],
                details={"reason": "No claims to analyze"}
            )
            
        specificity_scores = []
        
        for claim in claims:
            # Heuristics for specificity
            score = 0.5  # Base
            
            # Contains numbers/dates (specific facts)
            if any(c.isdigit() for c in claim):
                score += 0.15
                
            # Contains proper nouns (specific entities)
            proper_nouns = [w for w in claim.split() if w[0].isupper() and len(w) > 2]
            if proper_nouns:
                score += min(len(proper_nouns) * 0.05, 0.2)
                
            # Contains technical terms
            tech_terms = ["api", "algorithm", "framework", "protocol", "database",
                         "kubernetes", "docker", "python", "javascript", "sql"]
            if any(t in claim.lower() for t in tech_terms):
                score += 0.1
                
            # Length penalty for overly vague short claims
            if len(claim.split()) < 5:
                score -= 0.1
                
            # Bonus for very detailed claims
            if len(claim.split()) > 20:
                score += 0.1
                
            specificity_scores.append(max(0.0, min(1.0, score)))
            
        avg_specificity = sum(specificity_scores) / len(specificity_scores)
        
        return FactorScore(
            factor=ConfidenceFactor.CLAIM_SPECIFICITY,
            score=avg_specificity,
            weight=self.weights[ConfidenceFactor.CLAIM_SPECIFICITY],
            weighted_score=avg_specificity * self.weights[ConfidenceFactor.CLAIM_SPECIFICITY],
            details={
                "avg_specificity": avg_specificity,
                "individual_scores": specificity_scores,
                "claim_count": len(claims)
            }
        )
        
    def _score_model_consistency(self, hallucination_result: Any) -> FactorScore:
        """Score based on model consistency (from hallucination detector)."""
        if not hallucination_result:
            return FactorScore(
                factor=ConfidenceFactor.MODEL_CONSISTENCY,
                score=0.5,
                weight=self.weights[ConfidenceFactor.MODEL_CONSISTENCY],
                weighted_score=0.5 * self.weights[ConfidenceFactor.MODEL_CONSISTENCY],
                details={"reason": "No hallucination detection result"}
            )
            
        # Use consistency confidence directly
        consistency_confidence = getattr(hallucination_result.consistency, 'confidence', 0.5)
        is_hallucinated = getattr(hallucination_result, 'is_hallucinated', False)
        
        if is_hallucinated:
            score = 1.0 - consistency_confidence  # Invert for hallucinated
        else:
            score = consistency_confidence
            
        return FactorScore(
            factor=ConfidenceFactor.MODEL_CONSISTENCY,
            score=score,
            weight=self.weights[ConfidenceFactor.MODEL_CONSISTENCY],
            weighted_score=score * self.weights[ConfidenceFactor.MODEL_CONSISTENCY],
            details={
                "consistency_level": getattr(hallucination_result.consistency, 'level', 'unknown').value,
                "consistency_confidence": consistency_confidence,
                "is_hallucinated": is_hallucinated,
                "hallucination_score": getattr(hallucination_result, 'hallucination_score', 0.5)
            }
        )
        
    async def _score_agent_track_record(
        self,
        agent_id: str,
        session_id: str
    ) -> FactorScore:
        """Score based on agent's historical accuracy."""
        # Get agent's past validations
        validations = self.state_manager.list_validations(session_id, agent_id)
        
        if not validations:
            return FactorScore(
                factor=ConfidenceFactor.AGENT_TRACK_RECORD,
                score=0.5,  # Neutral for new agents
                weight=self.weights[ConfidenceFactor.AGENT_TRACK_RECORD],
                weighted_score=0.5 * self.weights[ConfidenceFactor.AGENT_TRACK_RECORD],
                details={"reason": "No validation history", "validations": 0}
            )
            
        passed = sum(1 for v in validations if v.status.value == "passed")
        total = len(validations)
        pass_rate = passed / total if total > 0 else 0.5
        
        # Also consider cross-validations
        cross_validations = self.state_manager.list_cross_validations(session_id)
        agent_cross = [v for v in cross_validations 
                      if v.primary_agent_id == agent_id or v.secondary_agent_id == agent_id]
        
        cross_consistent = sum(1 for v in agent_cross if v.status.value == "consistent")
        cross_total = len(agent_cross)
        cross_rate = cross_consistent / cross_total if cross_total > 0 else 0.5
        
        # Weighted: 60% validations, 40% cross-validations
        score = 0.6 * pass_rate + 0.4 * cross_rate
        
        return FactorScore(
            factor=ConfidenceFactor.AGENT_TRACK_RECORD,
            score=score,
            weight=self.weights[ConfidenceFactor.AGENT_TRACK_RECORD],
            weighted_score=score * self.weights[ConfidenceFactor.AGENT_TRACK_RECORD],
            details={
                "validation_pass_rate": pass_rate,
                "validations_total": total,
                "cross_validation_consistency_rate": cross_rate,
                "cross_validations_total": cross_total
            }
        )
        
    def _determine_tier(self, score: float) -> str:
        """Determine confidence tier from score."""
        if score >= 0.8:
            return "high"
        elif score >= 0.6:
            return "medium"
        elif score >= 0.4:
            return "low"
        else:
            return "very_low"
            
    async def score(
        self,
        claims: List[str],
        verification_results: List[VerificationResult],
        hallucination_result: Optional[Any] = None,
        agent_id: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> ConfidenceResult:
        """Calculate overall confidence score."""
        logger.info(f"Scoring confidence for {len(claims)} claims...")
        
        # Extract all sources from verification results
        all_sources = []
        for v in verification_results:
            all_sources.extend(v.sources)
            
        # Score each factor
        factor_scores = [
            self._score_source_authority(all_sources),
            self._score_source_recency(all_sources),
            self._score_corroboration(verification_results),
            self._score_claim_specificity(claims),
            self._score_model_consistency(hallucination_result),
        ]
        
        # Add agent track record if available
        if agent_id and session_id:
            track_record = await self._score_agent_track_record(agent_id, session_id)
            factor_scores.append(track_record)
            
        # Calculate overall score
        total_weighted = sum(f.weighted_score for f in factor_scores)
        total_weight = sum(f.weight for f in factor_scores)
        overall_score = total_weighted / total_weight if total_weight > 0 else 0.0
        
        tier = self._determine_tier(overall_score)
        
        return ConfidenceResult(
            overall_score=overall_score,
            factor_scores=factor_scores,
            tier=tier,
            claims_analyzed=len(claims),
            metadata={
                "weights_used": {f.factor.value: f.weight for f in factor_scores},
                "factor_breakdown": {f.factor.value: f.score for f in factor_scores}
            }
        )
        
    async def score_agent_output(
        self,
        agent_output: str,
        original_prompt: str,
        session_id: str,
        agent_id: str,
        verification_results: Optional[List[VerificationResult]] = None,
        hallucination_result: Optional[Any] = None
    ) -> ConfidenceResult:
        """Score confidence for a complete agent output."""
        # Extract claims from agent output (simple sentence splitting for now)
        import re
        claims = [s.strip() for s in re.split(r'[.!?]+', agent_output) if len(s.strip()) > 10]
        
        # If no verification results provided, run verification
        if verification_results is None:
            verification_results = await self.source_verifier.verify_multiple_claims(
                claims, session_id, agent_id
            )
            
        return await self.score(
            claims=claims,
            verification_results=verification_results,
            hallucination_result=hallucination_result,
            agent_id=agent_id,
            session_id=session_id
        )