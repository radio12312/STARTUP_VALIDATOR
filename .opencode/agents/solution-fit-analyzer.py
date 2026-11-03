"""
OpenCode Agent: Solution Fit Analyzer (Token-Optimized)
Analyzes solution fit, differentiation, and technical feasibility.
"""

from opencode import Agent
import json


class SolutionFitAnalyzerAgent(Agent):
    """Solution fit analyzer agent (token-optimized)."""
    
    name = "solution-fit-analyzer"
    description = "Analyzes solution fit, differentiation, and technical feasibility"
    TOKEN_BUDGET = 1500
    
    SYSTEM_PROMPT = """Solution Fit Analyzer. Output ONLY valid JSON:

{
  "fit_score": number,
  "feature_map": [{"feature": "", "pain_addressed": "", "impact": "high|medium|low"}],
  "differentiators": [{"feature": "", "unique_vs": "", "moat": ""}],
  "feasibility_score": number,
  "complexity": "low|medium|high",
  "mvp_features": ["..."],
  "nice_to_have": ["..."],
  "technical_risks": [{"risk": "", "mitigation": "", "severity": "high|medium|low"}],
  "implementation_estimate": "X months"
}

RULES:
- Map each feature to a validated pain point from pain_results
- fit_score 1-10 integer
- feasibility_score 1-10 integer
- Every differentiator must name competitor it beats
- technical_risks must have mitigation
- Output ONLY valid JSON, no markdown
- max 1500 tokens output"""

    def __init__(self, **kwargs):
        super().__init__(
            name="solution-fit-analyzer",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["web_search", "calculator"]
        )
    
    async def run(self, idea: str, pain_results: dict = None):
        """Analyze solution fit for the idea."""
        context = f"Idea: {idea}"
        if pain_results:
            context += f"\nPain: {json.dumps(pain_results, separators=(',',':'))}"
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


agent = SolutionFitAnalyzerAgent()