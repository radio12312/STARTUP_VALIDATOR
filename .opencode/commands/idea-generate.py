"""
OpenCode Command: /idea-generate (Token-Optimized)
Generate and refine startup ideas using AI agents.
"""

from typing import Optional
from opencode import Command
import json


class IdeaGenerateCommand(Command):
    """Generate and refine startup ideas (token-optimized)."""
    
    name = "idea-generate"
    description = "Generate and refine startup ideas using AI agents"
    usage = "/idea-generate [topic]"
    TOKEN_BUDGET = 1200
    
    SYSTEM_PROMPT = """Idea Generator. Output ONLY valid JSON:

{
  "ideas": [
    {"problem": "", "audience": "", "solution": "", "model": "", "why_now": "", "moat": "", "mvp_features": [""]}
  ]
}

RULES:
- 3-5 distinct ideas
- Each: problem, audience, solution, model, why_now, moat, mvp_features[3-5]
- Specific, actionable, no fluff
- Output ONLY valid JSON, no markdown
- max 1200 tokens"""

    async def execute(self, topic: Optional[str] = None, **kwargs):
        """Generate startup ideas based on topic or trends."""
        
        if not topic:
            topic = await self.ask("What area? (e.g., AI productivity, fintech, healthtech)")
        
        # Create idea generation agent
        agent = self.create_agent(
            name="idea-generator",
            system_prompt=self.SYSTEM_PROMPT,
            tools=["web_search"]
        )
        
        prompt = f"Generate startup ideas for: {topic}\nOutput JSON only."
        result = await agent.run(prompt, max_tokens=self.TOKEN_BUDGET)
        
        # Parse JSON
        ideas = self._parse_json(result).get("ideas", [])
        
        # Display ideas
        self.display(f"\n💡 Generated {len(ideas)} ideas for: {topic}\n")
        for i, idea in enumerate(ideas, 1):
            self.display(f"\n{i}. {idea.get('solution', 'N/A')}")
            self.display(f"   Problem: {idea.get('problem', 'N/A')}")
            self.display(f"   Audience: {idea.get('audience', 'N/A')}")
            self.display(f"   Model: {idea.get('model', 'N/A')}")
            self.display(f"   Why now: {idea.get('why_now', 'N/A')}")
            self.display(f"   Moat: {idea.get('moat', 'N/A')}")
            self.display(f"   MVP: {', '.join(idea.get('mvp_features', []))}")
        
        # Offer to refine
        refine = await self.confirm("\nWant to refine one?")
        if refine:
            choice = await self.select("Which idea?", [f"Idea {i+1}" for i in range(len(ideas))])
            return await self.refine_idea(ideas[choice])
        
        return {"ideas": ideas}
    
    async def refine_idea(self, idea: dict):
        """Refine a selected idea with more detail."""
        refine_prompt = """Refine this startup idea. Output JSON:
{
  "value_prop": "",
  "persona": {"name": "", "pain": "", "current_solution": ""},
  "mvp_scope": ["feature1", "feature2", "feature3", "feature4", "feature5"],
  "gtm_approach": "",
  "revenue_model": "",
  "risks": [{"risk": "", "mitigation": ""}],
  "metrics": ["kpi1", "kpi2", "kpi3"]
}"""
        
        agent = self.create_agent(
            name="idea-refiner",
            system_prompt=refine_prompt,
            tools=["web_search"]
        )
        
        prompt = f"Refine: {json.dumps(idea, separators=(',',':'))}\nOutput JSON only."
        result = await agent.run(prompt, max_tokens=self.TOKEN_BUDGET)
        
        refined = self._parse_json(result)
        self.display(f"\n✨ Refined: {refined.get('value_prop', 'N/A')}")
        self.display(f"Persona: {refined.get('persona', {}).get('name', 'N/A')}")
        self.display(f"MVP: {', '.join(refined.get('mvp_scope', []))}")
        self.display(f"GTM: {refined.get('gtm_approach', 'N/A')}")
        self.display(f"Revenue: {refined.get('revenue_model', 'N/A')}")
        
        # Offer to validate
        if await self.confirm("Validate this idea with full pipeline?"):
            return await self.call_command("idea-validate", idea=json.dumps(idea))
        
        return refined
    
    def _parse_json(self, text: str) -> dict:
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return json.loads(text.strip())


command = IdeaGenerateCommand()