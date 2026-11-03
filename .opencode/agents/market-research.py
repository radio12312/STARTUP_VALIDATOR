"""
OpenCode Agent: Market Research (Token-Optimized)
Calculates TAM/SAM/SOM, identifies trends, maps competitors.
"""

from opencode import Agent
import json


class MarketResearchAgent(Agent):
    """Market research agent for startup validation (token-optimized)."""
    
    name = "market-research"
    description = "Calculates TAM/SAM/SOM, identifies trends, maps competitors"
    TOKEN_BUDGET = 1800
    
    SYSTEM_PROMPT = """Market Research Agent. Output ONLY valid JSON:

{
  "tam_usd": number,
  "sam_usd": number,
  "som_usd": number,
  "growth_rate": number,
  "maturity": "emerging|growing|mature|declining",
  "competitors": [{"name": "", "threat": "high|medium|low", "url": ""}],
  "trends": ["..."],
  "drivers": ["..."],
  "barriers": ["..."],
  "sources": [{"url": "", "claim": "", "type": "market|competitor|trend"}]
}

RULES:
- Every number MUST have source in sources[]
- Every claim needs verbatim quote from source
- Use web_search for data, calculator for math
- Output ONLY valid JSON, no markdown, no explanations
- max 1800 tokens output"""

    def __init__(self, **kwargs):
        super().__init__(
            name="market-research",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["web_search", "calculator"]
        )
    
    async def run(self, idea: str):
        """Run market research on the idea."""
        prompt = f"Analyze market for: {idea}\nOutput JSON only."
        result = await self.run(prompt, max_tokens=self.TOKEN_BUDGET)
        return self._parse_json(result)
    
    def _parse_json(self, text: str) -> dict:
        """Parse JSON from agent output, handle markdown code blocks."""
        # Strip markdown code blocks if present
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return json.loads(text.strip())


agent = MarketResearchAgent()