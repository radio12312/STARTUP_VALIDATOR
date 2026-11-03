"""
OpenCode Agent: Report Generator (Token-Optimized)
Generates comprehensive validation reports and executive summaries.
"""

from opencode import Agent
import json


class ReportGeneratorAgent(Agent):
    """Report generation agent (token-optimized)."""
    
    name = "report-generator"
    description = "Generates comprehensive validation reports and executive summaries"
    TOKEN_BUDGET = 2500
    
    SYSTEM_PROMPT = """Report Generator. Output ONLY valid JSON:

{
  "executive_summary": "1 paragraph: decision + confidence + key reason",
  "decision": "GO|CONDITIONAL|NO_GO",
  "confidence": number,
  "metrics": {"tam_usd":number,"sam_usd":number,"som_usd":number,"pain_score":number,"fit_score":number,"viability_score":number,"ltv_cac":number,"payback_months":number,"gross_margin":number},
  "stages": {
    "market": {"score":number,"summary":"","tam":number,"growth":number},
    "pain": {"score":number,"summary":"","wtp_signals":number,"evidence_count":number},
    "solution": {"score":number,"summary":"","differentiators":number,"risks":number},
    "business": {"score":number,"summary":"","ltv_cac":number,"payback":number,"margin":number},
    "gtm": {"score":number,"summary":"","channels":number,"ltv_cac":number}
  },
  "decision_reasoning": "",
  "risks": [{"risk": "", "severity": "high|medium|low", "mitigation": ""}],
  "actions": {"immediate": ["..."], "short_term": ["..."], "medium_term": ["..."]}
}

RULES:
- One paragraph executive summary
- All numbers from previous stages
- Decision from weighted scores
- Action items prioritized
- Output ONLY valid JSON, no markdown
- max 2500 tokens output"""

    def __init__(self, **kwargs):
        super().__init__(
            name="report-generator",
            model=self.get_model(),
            system_prompt=self.SYSTEM_PROMPT,
            tools=["file_ops"]
        )
    
    async def run(self, idea: str, all_results: dict, decision: dict):
        context = f"Idea: {idea}\nAll: {json.dumps(all_results, separators=(',',':'))}\nDecision: {json.dumps(decision, separators=(',',':'))}"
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


agent = ReportGeneratorAgent()