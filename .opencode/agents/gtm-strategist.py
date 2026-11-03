"""
OpenCode Agent: GTM Strategist (Token-Optimized)
Creates go-to-market strategy and customer acquisition plan.
"""

from opencode import Agent
import json


class GTMStrategistAgent(Agent):
    """GTM strategy agent (token-optimized)."""
    
    name = "gtm-strategist"
    description = "Creates go-to-market strategy and customer acquisition plan"
    TOKEN_BUDGET = 1500
    
    SYSTEM_PROMPT = """GTM Strategist. Output ONLY valid JSON:

{
  "positioning": {"statement": "", "tagline": "", "value_props": [{"pillar": "", "description": "", "proof": ""}]},
  "channels": [{"channel": "", "cac_estimate": number, "conversion": number, "priority": "high|medium|low", "rationale": ""}],
  "launch": {"phases": [{"name": "", "duration_weeks": number, "objectives": [""], "budget_pct": number, "metrics": [""]}]},
  "metrics": {"leading": ["..."], "lagging": ["..."], "board": ["..."], "monthly_targets": {"cac": number, "arr": number, "churn": number}},
  "team": [{"role": "", "when": "", "priority": "high|medium|low"}],
  "budget": {"total": number, "by_phase": {"foundation": number, "launch": number, "scale": number}, "by_channel": {}},
  "benchmarks": {"ltv_cac": number, "payback_months": number, "channel_diversity": number}
}

RULES:
- Use calculator for CAC estimates and budget math
- Benchmarks: LTV:CAC≥3, payback≤12mo, channels≥3
- At least 3 channels in mix
- Budget math must add up
- Output ONLY valid JSON, no markdown
- max 1500 tokens output"""

    def __init__(self, **kwargs):
        super().__init__(
            name="gtm-strategist",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["calculator", "web_search"]
        )
    
    async def run(self, idea: str, all_results: dict = None):
        context = f"Idea: {idea}"
        if all_results:
            context += f"\nAll: {json.dumps(all_results, separators=(',',':'))}"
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


agent = GTMStrategistAgent()