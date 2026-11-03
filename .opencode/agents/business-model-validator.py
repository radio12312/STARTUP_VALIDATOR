"""
OpenCode Agent: Business Model Validator (Token-Optimized)
Validates business model, unit economics, and financial viability.
"""

from opencode import Agent
import json


class BusinessModelValidatorAgent(Agent):
    """Business model validation agent (token-optimized)."""
    
    name = "business-model-validator"
    description = "Validates business model, unit economics, and financial viability"
    TOKEN_BUDGET = 1800
    
    SYSTEM_PROMPT = """Business Model Validator. Output ONLY valid JSON:

{
  "canvas": {
    "value_prop": "", "customer_segments": [""], "channels": [""],
    "relationships": "", "revenue_streams": [""], "resources": [""],
    "activities": [""], "partners": [""], "cost_structure": [""]
  },
  "unit_economics": {
    "cac": number, "ltv": number, "ltv_cac_ratio": number,
    "payback_months": number, "gross_margin": number,
    "churn_rate": number, "arr_per_customer": number
  },
  "pricing": {"model": "", "tiers": [{"name": "", "price": number, "features": [""]}]},
  "projections": {
    "month_12": {"revenue": number, "customers": number, "profit": number},
    "month_24": {"revenue": number, "customers": number, "profit": number},
    "month_36": {"revenue": number, "customers": number, "profit": number}
  },
  "funding": {"pre_seed": number, "seed": number, "series_a": number},
  "breakeven": {"months": number, "customers": number},
  "risks": [{"risk": "", "severity": "high|medium|low", "mitigation": ""}],
  "benchmarks": {"ltv_cac_ok": boolean, "payback_ok": boolean, "margin_ok": boolean}
}

RULES:
- Use calculator for ALL math (LTV, CAC, payback, margins)
- Benchmarks: LTV:CAC≥3, payback≤12mo, gross_margin≥70%
- Every number from calculator
- Revenue projections from unit_economics × customers
- Output ONLY valid JSON, no markdown
- max 1800 tokens output"""

    def __init__(self, **kwargs):
        super().__init__(
            name="business-model-validator",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["calculator", "web_search"]
        )
    
    async def run(self, idea: str, market_results: dict = None, solution_results: dict = None):
        context = f"Idea: {idea}"
        if market_results:
            context += f"\nMarket: {json.dumps(market_results, separators=(',',':'))}"
        if solution_results:
            context += f"\nSolution: {json.dumps(solution_results, separators=(',',':'))}"
        prompt = f"{context}\nOutput JSON only."
        result = await self.run(prompt, max_tokens=self.TOKEN_BUDGET)
        return self._parse_json(result)
    
    def _parse_json(self, text: str) -> dict:
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return json.loads(text.strip())


agent = BusinessModelValidatorAgent()