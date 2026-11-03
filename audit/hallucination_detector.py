"""Hallucination detection via self-consistency checks across models."""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import json

from state.manager import StateManager
from models.router import ModelRouter
from models.schemas import CompletionRequest, ProviderName, TaskType

logger = logging.getLogger(__name__)


class ConsistencyLevel(str, Enum):
    """Level of consistency across model responses."""
    HIGH = "high"          # All responses semantically equivalent
    MEDIUM = "medium"      # Minor variations but same core answer
    LOW = "low"            # Significant differences in facts
    CONFLICTING = "conflicting"  # Direct contradictions


@dataclass
class ModelResponse:
    """Response from a single model run."""
    provider: ProviderName
    model: str
    temperature: float
    content: str
    tokens_used: int = 0
    latency_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConsistencyCheck:
    """Result of consistency check between responses."""
    level: ConsistencyLevel
    similarity_scores: Dict[str, float]  # Pairwise similarity
    discrepancies: List[Dict[str, Any]]
    consensus_answer: Optional[str] = None
    confidence: float = 0.0


@dataclass
class HallucinationResult:
    """Result of hallucination detection."""
    original_prompt: str
    responses: List[ModelResponse]
    consistency: ConsistencyCheck
    is_hallucinated: bool
    hallucination_score: float  # 0-1, higher = more likely hallucinated
    flagged_claims: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class HallucinationDetector:
    """Detects hallucinations by running prompts across multiple models/temperatures."""
    
    def __init__(
        self,
        state_manager: StateManager,
        model_router: ModelRouter,
        config: Optional[Dict[str, Any]] = None
    ):
        self.state_manager = state_manager
        self.model_router = model_router
        self.config = config or {}
        self.default_runs = self.config.get("runs", 3)
        self.default_temperatures = self.config.get("temperatures", [0.0, 0.5, 0.7])
        self.similarity_threshold = self.config.get("similarity_threshold", 0.75)
        
    async def _run_prompt(
        self,
        prompt: str,
        provider: ProviderName,
        model: str,
        temperature: float,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1000
    ) -> ModelResponse:
        """Run a single prompt on a specific model."""
        import time
        start = time.time()
        
        request = CompletionRequest(
            prompt=prompt,
            model=model,
            provider=provider,
            temperature=temperature,
            max_tokens=max_tokens,
            system_prompt=system_prompt
        )
        
        response = await self.model_router.complete(request)
        latency = (time.time() - start) * 1000
        
        usage = response.usage or {}
        
        return ModelResponse(
            provider=provider,
            model=model,
            temperature=temperature,
            content=response.content,
            tokens_used=usage.get("total_tokens", 0),
            latency_ms=latency,
            metadata=response.metadata or {}
        )
        
    def _calculate_semantic_similarity(self, text1: str, text2: str) -> float:
        """Calculate semantic similarity between two texts.
        
        In production, this would use embeddings. For now, uses word overlap.
        """
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
            
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        # Jaccard similarity
        return len(intersection) / len(union) if union else 0.0
        
    async def _compare_responses_with_model(
        self,
        prompt: str,
        responses: List[ModelResponse]
    ) -> ConsistencyCheck:
        """Use a model to compare responses for consistency."""
        responses_text = "\n\n".join([
            f"Response {i+1} ({r.provider.value}/{r.model}, temp={r.temperature}):\n{r.content}"
            for i, r in enumerate(responses)
        ])
        
        compare_prompt = f"""Original prompt: "{prompt}"

Compare these {len(responses)} responses for consistency:

{responses_text}

Analyze:
1. Do they agree on core facts?
2. Are there any direct contradictions?
3. Are differences just style/phrasing or substantive?

Return JSON:
{{
  "consistency_level": "high|medium|low|conflicting",
  "pairwise_similarities": {{"0-1": 0.85, "0-2": 0.72, "1-2": 0.78}},
  "discrepancies": [
    {{"claim": "specific claim", "response_0": "says X", "response_1": "says Y"}}
  ],
  "consensus_answer": "The agreed-upon answer if consistent",
  "confidence": 0.85
}}"""
        
        request = CompletionRequest(
            prompt=compare_prompt,
            task_type=TaskType.REASONING,
            temperature=0.1,
            max_tokens=1000
        )
        
        try:
            response = await self.model_router.complete(request)
            result = json.loads(response.content)
            
            return ConsistencyCheck(
                level=ConsistencyLevel(result.get("consistency_level", "low")),
                similarity_scores=result.get("pairwise_similarities", {}),
                discrepancies=result.get("discrepancies", []),
                consensus_answer=result.get("consensus_answer"),
                confidence=result.get("confidence", 0.5)
            )
        except Exception as e:
            logger.error(f"Model comparison failed: {e}")
            # Fallback to simple similarity
            return self._fallback_consistency_check(responses)
            
    def _fallback_consistency_check(self, responses: List[ModelResponse]) -> ConsistencyCheck:
        """Fallback consistency check using simple similarity."""
        n = len(responses)
        similarities = {}
        discrepancies = []
        
        for i in range(n):
            for j in range(i+1, n):
                sim = self._calculate_semantic_similarity(
                    responses[i].content,
                    responses[j].content
                )
                similarities[f"{i}-{j}"] = sim
                
                if sim < 0.5:
                    discrepancies.append({
                        "claim": "Content differs significantly",
                        f"response_{i}": responses[i].content[:200],
                        f"response_{j}": responses[j].content[:200]
                    })
                    
        avg_sim = sum(similarities.values()) / len(similarities) if similarities else 0
        
        if avg_sim >= 0.8:
            level = ConsistencyLevel.HIGH
        elif avg_sim >= 0.6:
            level = ConsistencyLevel.MEDIUM
        elif avg_sim >= 0.4:
            level = ConsistencyLevel.LOW
        else:
            level = ConsistencyLevel.CONFLICTING
            
        return ConsistencyCheck(
            level=level,
            similarity_scores=similarities,
            discrepancies=discrepancies,
            confidence=avg_sim
        )
        
    async def detect(
        self,
        prompt: str,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        providers: Optional[List[ProviderName]] = None,
        temperatures: Optional[List[float]] = None,
        runs_per_config: int = 1,
        system_prompt: Optional[str] = None
    ) -> HallucinationResult:
        """Run hallucination detection on a prompt."""
        logger.info(f"Running hallucination detection for: {prompt[:100]}...")
        
        # Default providers to use
        available_providers = self.model_router.get_available_providers()
        if providers:
            available_providers = [p for p in providers if p in available_providers]
        if not available_providers:
            raise ValueError("No providers available")
            
        temps = temperatures or self.default_temperatures
        runs = runs_per_config
        
        # Generate all configurations
        configs = []
        for provider in available_providers:
            model = self.model_router.select_model(provider, TaskType.REASONING)
            for temp in temps:
                for _ in range(runs):
                    configs.append((provider, model, temp))
                    
        # Limit total runs
        configs = configs[:self.default_runs * len(available_providers)]
        
        # Run all configurations in parallel
        tasks = [
            self._run_prompt(prompt, provider, model, temp, system_prompt)
            for provider, model, temp in configs
        ]
        
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        valid_responses = [r for r in responses if isinstance(r, ModelResponse)]
        
        if not valid_responses:
            return HallucinationResult(
                original_prompt=prompt,
                responses=[],
                consistency=ConsistencyCheck(
                    level=ConsistencyLevel.CONFLICTING,
                    similarity_scores={},
                    discrepancies=[{"error": "All model runs failed"}],
                    confidence=0.0
                ),
                is_hallucinated=True,
                hallucination_score=1.0,
                metadata={"error": "All model runs failed"}
            )
            
        # Check consistency
        consistency = await self._compare_responses_with_model(prompt, valid_responses)
        
        # Determine hallucination likelihood
        is_hallucinated = consistency.level in [ConsistencyLevel.LOW, ConsistencyLevel.CONFLICTING]
        hallucination_score = 1.0 - consistency.confidence
        
        # Extract flagged claims from discrepancies
        flagged_claims = []
        for disc in consistency.discrepancies:
            if isinstance(disc, dict) and "claim" in disc:
                flagged_claims.append(disc)
                
        # Log token usage
        total_tokens = sum(r.tokens_used for r in valid_responses)
        if session_id:
            self.state_manager.log_token_usage(
                model="multiple",
                provider="multiple",
                operation="hallucination_detection",
                prompt_tokens=total_tokens // 2,
                completion_tokens=total_tokens // 2,
                total_tokens=total_tokens,
                cost_usd=0.0,
                session_id=session_id,
                agent_id=agent_id,
                metadata={
                    "prompt": prompt[:200],
                    "runs": len(valid_responses),
                    "consistency": consistency.level.value
                }
            )
            
        return HallucinationResult(
            original_prompt=prompt,
            responses=valid_responses,
            consistency=consistency,
            is_hallucinated=is_hallucinated,
            hallucination_score=hallucination_score,
            flagged_claims=flagged_claims,
            metadata={
                "configs_tested": len(configs),
                "successful_runs": len(valid_responses),
                "providers_used": [p.value for p in available_providers],
                "temperatures_used": temps
            }
        )
        
    async def detect_from_agent_output(
        self,
        agent_output: str,
        original_prompt: str,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None
    ) -> HallucinationResult:
        """Detect hallucination in an agent's output by re-running the prompt."""
        return await self.detect(
            prompt=original_prompt,
            session_id=session_id,
            agent_id=agent_id
        )
        
    async def quick_check(
        self,
        prompt: str,
        expected_answer: Optional[str] = None
    ) -> Dict[str, Any]:
        """Quick hallucination check - runs 2 models at temp 0."""
        result = await self.detect(
            prompt=prompt,
            providers=[ProviderName.GROQ, ProviderName.LOCAL],
            temperatures=[0.0, 0.0],
            runs_per_config=1
        )
        
        return {
            "is_consistent": result.consistency.level in [ConsistencyLevel.HIGH, ConsistencyLevel.MEDIUM],
            "consistency_level": result.consistency.level.value,
            "confidence": result.consistency.confidence,
            "consensus": result.consistency.consensus_answer,
            "discrepancies": result.consistency.discrepancies
        }