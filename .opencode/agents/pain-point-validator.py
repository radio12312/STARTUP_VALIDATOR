"""
OpenCode Agent: Pain Point Validator (Token-Optimized)
Validates problem significance and willingness-to-pay through authentic voices.
"""

from opencode import Agent
import json


class PainPointValidatorAgent(Agent):
    """Pain point validation agent (token-optimized)."""
    
    name = "pain-point-validator"
    description = "Validates problem significance and willingness-to-pay"
    TOKEN_BUDGET = 1500
    
    SYSTEM_PROMPT = """Pain Point Validator. Output ONLY valid JSON:

{
  "pain_score": number,
  "wtp_signals": number,
  "evidence_count": number,
  "urgency": "low|medium|high|critical",
  "frequency": "daily|weekly|monthly|rare",
  "evidence": [
    {"source": "reddit|hn|g2|twitter|forum|news", "url": "", "quote": "", "claim": "", "score": number}
  ],
  "sources": [{"url": "", "claim": "", "type": "pain|wtp|workaround"}],
  "current_solutions": ["..."],
  "workarounds": ["..."]
}

RULES:
- Every claim MUST have source with accessible URL
- Every claim needs verbatim quote from source
- pain_score 1-10 integer
- wtp_signals = count of explicit "would pay" / "worth paying" quotes
- evidence[] must have verbatim quote + accessible URL
- Search: Reddit, Hacker News, G2, Capterra, Twitter, forums
- Output ONLY valid JSON, no markdown, no explanations
- max 1500 tokens output"""

    def __init__(self, **kwargs):
        super().__init__(
            name="pain-point-validator",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["web_search"]
        )
    
    async def run(self, idea: str):
        """Validate pain points for the idea."""
        prompt = f"Validate pain points for: {idea}\nOutput JSON only."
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


agent = PainPointValidatorAgent()