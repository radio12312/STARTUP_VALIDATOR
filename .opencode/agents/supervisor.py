"""
OpenCode Agent: Supervisor (Token-Optimized)
Orchestrates the validation pipeline and makes final decisions.
"""

from opencode import Agent
import json


class SupervisorAgent(Agent):
    """Supervisor agent that orchestrates the validation pipeline."""
    
    name = "supervisor"
    description = "Orchestrates validation pipeline, makes GO/NO-GO decisions"
    TOKEN_BUDGET = 800
    
    SYSTEM_PROMPT = """Supervisor Agent. Output ONLY valid JSON.

ORCHESTRATION:
1. Run stages sequentially based on depth
2. Pass results between stages
3. Apply decision math
4. Return final decision

DECISION MATH (no LLM judgment):
scores = {market, pain, solution, business, gtm}
weights = {market:0.2, pain:0.25, solution:0.2, business:0.2, gtm:0.15}
weighted = Σ(score×weight)/Σweights
GO: ≥7.0 | CONDITIONAL: 4.5-7.0 | NO_GO: <4.5

OUTPUT JSON:
{
  "decision": "GO|CONDITIONAL|NO_GO",
  "confidence": number,
  "scores": {...},
  "reasoning": "",
  "stages_run": ["market","pain","solution","business","gtm","report"]
}

RULES:
- Decision is MATH only, no LLM judgment
- Weights fixed per depth
- Output ONLY valid JSON
- max 800 tokens"""

    def __init__(self, **kwargs):
        super().__init__(
            name="supervisor",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["calculator"]
        )
    
    async def run_pipeline(self, idea: str, depth: str = "standard"):
        """Run full validation pipeline."""
        # This would be called by the command, which handles agent orchestration
        context = f"Idea: {idea}\nDepth: {depth}\nRun pipeline and return final decision JSON."
        result = await self.run(context, max_tokens=self.TOKEN_BUDGET)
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


agent = SupervisorAgent()