"""Unified audit pipeline combining all audit components."""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from state.manager import StateManager
from models.router import ModelRouter
from audit.source_verifier import SourceVerifier, VerificationResult
from audit.hallucination_detector import HallucinationDetector, HallucinationResult
from audit.confidence_scorer import ConfidenceScorer, ConfidenceResult
from audit.token_tracker import TokenTracker, OperationType, EfficiencyMetrics

logger = logging.getLogger(__name__)


class AuditStatus(str, Enum):
    """Status of an audit."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class AuditConfig:
    """Configuration for audit pipeline."""
    run_source_verification: bool = True
    run_hallucination_detection: bool = True
    run_confidence_scoring: bool = True
    track_tokens: bool = True
    max_sources_per_claim: int = 3
    hallucination_runs: int = 3
    confidence_threshold: float = 0.7
    save_results: bool = True


@dataclass
class AuditResult:
    """Complete audit result for an agent output."""
    session_id: str
    agent_id: str
    task_id: Optional[str]
    status: AuditStatus
    original_prompt: str
    agent_output: str
    
    # Component results
    verification_results: List[VerificationResult] = field(default_factory=list)
    hallucination_result: Optional[HallucinationResult] = None
    confidence_result: Optional[ConfidenceResult] = None
    token_usage: Optional[Dict[str, Any]] = None
    efficiency_metrics: Optional[EfficiencyMetrics] = None
    
    # Summary
    overall_score: float = 0.0
    passed: bool = False
    flagged_issues: List[Dict[str, Any]] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    
    # Metadata
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    duration_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class AuditManager:
    """Unified audit pipeline for agent outputs."""
    
    def __init__(
        self,
        state_manager: StateManager,
        model_router: ModelRouter,
        config: Optional[Dict[str, Any]] = None
    ):
        self.state_manager = state_manager
        self.model_router = model_router
        self.config = config or {}
        
        # Initialize components
        self.source_verifier = SourceVerifier(state_manager, model_router, config)
        self.hallucination_detector = HallucinationDetector(state_manager, model_router, config)
        self.confidence_scorer = ConfidenceScorer(state_manager, self.source_verifier, config)
        self.token_tracker = TokenTracker(state_manager, model_router, config)
        
        # Default audit config
        self.default_config = AuditConfig(**self.config.get("audit", {}))
        
    async def __aenter__(self):
        await self.source_verifier.__aenter__()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.source_verifier.__aexit__(exc_type, exc_val, exc_tb)
        
    async def audit_agent_output(
        self,
        session_id: str,
        agent_id: str,
        task_id: Optional[str],
        original_prompt: str,
        agent_output: str,
        config: Optional[AuditConfig] = None
    ) -> AuditResult:
        """Run complete audit on an agent's output."""
        config = config or self.default_config
        start_time = datetime.utcnow()
        
        logger.info(f"Starting audit for agent {agent_id}, task {task_id}")
        
        result = AuditResult(
            session_id=session_id,
            agent_id=agent_id,
            task_id=task_id,
            status=AuditStatus.RUNNING,
            original_prompt=original_prompt,
            agent_output=agent_output
        )
        
        try:
            # Extract claims from output
            claims = self._extract_claims(agent_output)
            logger.info(f"Extracted {len(claims)} claims from output")
            
            # Track token usage for audit itself
            audit_tokens = {"prompt": 0, "completion": 0, "total": 0}
            
            # 1. Source Verification
            if config.run_source_verification and claims:
                logger.info("Running source verification...")
                async with self.source_verifier as verifier:
                    verification_results = await verifier.verify_multiple_claims(
                        claims, session_id, agent_id, config.max_sources_per_claim
                    )
                result.verification_results = verification_results
                
                # Track tokens
                if config.track_tokens:
                    for v in verification_results:
                        audit_tokens["total"] += 100  # Estimate
                        
            # 2. Hallucination Detection
            if config.run_hallucination_detection:
                logger.info("Running hallucination detection...")
                hallucination_result = await self.hallucination_detector.detect(
                    prompt=original_prompt,
                    session_id=session_id,
                    agent_id=agent_id
                )
                result.hallucination_result = hallucination_result
                
            # 3. Confidence Scoring
            if config.run_confidence_scoring and claims:
                logger.info("Running confidence scoring...")
                confidence_result = await self.confidence_scorer.score(
                    claims=claims,
                    verification_results=result.verification_results,
                    hallucination_result=result.hallucination_result,
                    agent_id=agent_id,
                    session_id=session_id
                )
                result.confidence_result = confidence_result
                result.overall_score = confidence_result.overall_score
                result.passed = confidence_result.overall_score >= config.confidence_threshold
                
            # 4. Token Tracking & Efficiency
            if config.track_tokens:
                logger.info("Calculating token usage and efficiency...")
                result.token_usage = self._get_token_summary(session_id, agent_id)
                result.efficiency_metrics = self.token_tracker.calculate_efficiency(
                    session_id=session_id,
                    verified_claims=sum(1 for v in result.verification_results if v.is_supported),
                    completed_tasks=1
                )
                
            # Generate flagged issues and recommendations
            self._generate_issues_and_recommendations(result, config)
            
            result.status = AuditStatus.COMPLETED
            
        except Exception as e:
            logger.error(f"Audit failed: {e}")
            result.status = AuditStatus.FAILED
            result.flagged_issues.append({
                "type": "audit_error",
                "message": str(e)
            })
            
        finally:
            result.completed_at = datetime.utcnow()
            result.duration_ms = (result.completed_at - start_time).total_seconds() * 1000
            
            # Save audit result to state manager
            if config.save_results:
                await self._save_audit_result(result)
                
        logger.info(
            f"Audit completed: score={result.overall_score:.2f}, "
            f"passed={result.passed}, duration={result.duration_ms:.0f}ms"
        )
        
        return result
        
    def _extract_claims(self, text: str) -> List[str]:
        """Extract verifiable claims from text."""
        import re
        
        # Split into sentences
        sentences = re.split(r'[.!?]+', text)
        
        claims = []
        for s in sentences:
            s = s.strip()
            # Filter: reasonable length, not a question, not pure opinion
            if (len(s) > 20 and len(s) < 500 and 
                not s.endswith('?') and
                not s.lower().startswith(('i think', 'i believe', 'in my opinion', 'maybe', 'perhaps'))):
                claims.append(s)
                
        return claims[:20]  # Limit claims to process
        
    def _get_token_summary(self, session_id: str, agent_id: str) -> Dict[str, Any]:
        """Get token usage summary for audit."""
        session_summary = self.token_tracker.get_session_summary(session_id)
        agent_summary = self.token_tracker.get_agent_summary(session_id, agent_id)
        
        return {
            "session": {
                "total_tokens": session_summary.total_tokens,
                "total_cost_usd": session_summary.total_cost_usd,
                "by_model": session_summary.by_model,
                "by_provider": session_summary.by_provider,
                "by_operation": session_summary.by_operation
            },
            "agent": {
                "total_tokens": agent_summary.total_tokens,
                "total_cost_usd": agent_summary.total_cost_usd,
                "by_model": agent_summary.by_model,
                "by_provider": agent_summary.by_provider,
                "by_operation": agent_summary.by_operation
            }
        }
        
    def _generate_issues_and_recommendations(
        self,
        result: AuditResult,
        config: AuditConfig
    ) -> None:
        """Generate flagged issues and recommendations."""
        issues = []
        recommendations = []
        
        # Check verification results
        if result.verification_results:
            unsupported = [v for v in result.verification_results if not v.is_supported]
            if unsupported:
                issues.append({
                    "type": "unsupported_claims",
                    "count": len(unsupported),
                    "claims": [v.claim[:100] for v in unsupported[:3]]
                })
                recommendations.append(
                    f"Review {len(unsupported)} unsupported claim(s) - "
                    "provide citations or remove"
                )
                
        # Check hallucination
        if result.hallucination_result:
            if result.hallucination_result.is_hallucinated:
                issues.append({
                    "type": "potential_hallucination",
                    "score": result.hallucination_result.hallucination_score,
                    "consistency": result.hallucination_result.consistency.level.value
                })
                recommendations.append(
                    "Output shows inconsistency across models - "
                    "verify key facts independently"
                )
                
            if result.hallucination_result.flagged_claims:
                issues.append({
                    "type": "conflicting_claims",
                    "count": len(result.hallucination_result.flagged_claims)
                })
                
        # Check confidence
        if result.confidence_result:
            if result.confidence_result.tier in ["low", "very_low"]:
                issues.append({
                    "type": "low_confidence",
                    "tier": result.confidence_result.tier,
                    "score": result.confidence_result.overall_score
                })
                recommendations.append(
                    f"Confidence is {result.confidence_result.tier} "
                    f"({result.confidence_result.overall_score:.2f}) - "
                    "add more sources or clarify claims"
                )
                
            # Factor-specific recommendations
            for factor in result.confidence_result.factor_scores:
                if factor.score < 0.5:
                    if factor.factor.value == "source_authority":
                        recommendations.append("Use more authoritative sources (official, academic, reputable news)")
                    elif factor.factor.value == "source_recency":
                        recommendations.append("Use more recent sources")
                    elif factor.factor.value == "corroboration_count":
                        recommendations.append("Find additional corroborating sources")
                    elif factor.factor.value == "claim_specificity":
                        recommendations.append("Make claims more specific and verifiable")
                    elif factor.factor.value == "model_consistency":
                        recommendations.append("Output inconsistent across models - review for accuracy")
                    elif factor.factor.value == "agent_track_record":
                        recommendations.append("Agent has low historical accuracy - consider additional validation")
                        
        # Check token efficiency
        if result.efficiency_metrics:
            if result.efficiency_metrics.tokens_per_verified_claim > 5000:
                recommendations.append(
                    f"High token usage per verified claim "
                    f"({result.efficiency_metrics.tokens_per_verified_claim:.0f}) - "
                    "consider more focused prompts"
                )
                
        result.flagged_issues = issues
        result.recommendations = recommendations
        
    async def _save_audit_result(self, result: AuditResult) -> None:
        """Save audit result to state manager."""
        try:
            # Create validation checkpoint for the audit
            checkpoint = self.state_manager.create_validation(
                session_id=result.session_id,
                name=f"audit_{result.agent_id}_{result.task_id or 'output'}",
                validator="audit_manager",
                criteria={
                    "original_prompt": result.original_prompt[:500],
                    "agent_output": result.agent_output[:500],
                    "overall_score": result.overall_score,
                    "passed": result.passed,
                    "flagged_issues": result.flagged_issues,
                    "recommendations": result.recommendations
                },
                agent_id=result.agent_id,
                task_id=result.task_id,
                description=f"Audit of agent output - Score: {result.overall_score:.2f}"
            )
            
            # Update with result
            self.state_manager.update_validation(
                checkpoint=checkpoint,
                status=(
                    "passed" if result.passed else "failed"
                ),
                result={
                    "verification_results": [
                        {
                            "claim": v.claim,
                            "is_supported": v.is_supported,
                            "confidence": v.confidence,
                            "source_count": len(v.sources)
                        }
                        for v in result.verification_results
                    ],
                    "hallucination": {
                        "is_hallucinated": result.hallucination_result.is_hallucinated if result.hallucination_result else None,
                        "consistency": result.hallucination_result.consistency.level.value if result.hallucination_result else None
                    },
                    "confidence": {
                        "overall_score": result.confidence_result.overall_score if result.confidence_result else None,
                        "tier": result.confidence_result.tier if result.confidence_result else None
                    },
                    "efficiency": {
                        "tokens_per_claim": result.efficiency_metrics.tokens_per_verified_claim if result.efficiency_metrics else None,
                        "cost_per_claim": result.efficiency_metrics.cost_per_verified_claim if result.efficiency_metrics else None
                    }
                },
                score=result.overall_score
            )
            
        except Exception as e:
            logger.error(f"Failed to save audit result: {e}")
            
    async def quick_audit(
        self,
        session_id: str,
        agent_id: str,
        original_prompt: str,
        agent_output: str
    ) -> Dict[str, Any]:
        """Quick audit - just hallucination check and basic verification."""
        claims = self._extract_claims(agent_output)
        
        # Quick hallucination check
        hallucination = await self.hallucination_detector.quick_check(original_prompt)
        
        # Quick verification of top claims
        verification = []
        if claims:
            async with self.source_verifier as verifier:
                verification = await verifier.verify_multiple_claims(
                    claims[:3], session_id, agent_id, max_sources=2
                )
                
        return {
            "hallucination_check": hallucination,
            "verification": [
                {"claim": v.claim, "supported": v.is_supported, "confidence": v.confidence}
                for v in verification
            ],
            "claims_checked": len(verification),
            "overall_ok": hallucination.get("is_consistent", False) and all(v.is_supported for v in verification)
        }
        
    def get_audit_history(self, session_id: str) -> List[Dict[str, Any]]:
        """Get audit history for a session."""
        validations = self.state_manager.list_validations(session_id)
        audits = [v for v in validations if v.validator == "audit_manager"]
        
        return [
            {
                "checkpoint_id": a.checkpoint_id,
                "name": a.name,
                "status": a.status.value,
                "score": a.score,
                "created_at": a.created_at.isoformat(),
                "validated_at": a.validated_at.isoformat() if a.validated_at else None,
                "agent_id": a.agent_id,
                "task_id": a.task_id
            }
            for a in audits
        ]