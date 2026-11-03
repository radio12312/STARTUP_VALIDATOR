"""Audit Framework - Anti-hallucination and verification tools for agent outputs."""

from audit.source_verifier import (
    SourceVerifier,
    Source,
    VerificationResult,
    SourceAuthority,
)

from audit.hallucination_detector import (
    HallucinationDetector,
    HallucinationResult,
    ModelResponse,
    ConsistencyCheck,
    ConsistencyLevel,
)

from audit.confidence_scorer import (
    ConfidenceScorer,
    ConfidenceResult,
    FactorScore,
    ConfidenceFactor,
)

from audit.token_tracker import (
    TokenTracker,
    TokenUsageRecord,
    CostSummary,
    EfficiencyMetrics,
    OperationType,
)

from audit.manager import (
    AuditManager,
    AuditResult,
    AuditConfig,
    AuditStatus,
)

__all__ = [
    # Source Verifier
    "SourceVerifier",
    "Source",
    "VerificationResult",
    "SourceAuthority",
    
    # Hallucination Detector
    "HallucinationDetector",
    "HallucinationResult",
    "ModelResponse",
    "ConsistencyCheck",
    "ConsistencyLevel",
    
    # Confidence Scorer
    "ConfidenceScorer",
    "ConfidenceResult",
    "FactorScore",
    "ConfidenceFactor",
    
    # Token Tracker
    "TokenTracker",
    "TokenUsageRecord",
    "CostSummary",
    "EfficiencyMetrics",
    "OperationType",
    
    # Audit Manager
    "AuditManager",
    "AuditResult",
    "AuditConfig",
    "AuditStatus",
]

__version__ = "1.0.0"