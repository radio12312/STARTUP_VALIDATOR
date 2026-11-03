"""
OpenCode Skill: Pain Point Validation
Validates problem significance and willingness-to-pay through authentic user voices.
"""

from opencode import Skill, Agent


class PainPointValidationSkill(Skill):
    """Pain point validation capabilities."""
    
    name = "pain-point-validation"
    description = "Validate problem significance and willingness-to-pay"
    
    async def execute(self, idea: str, **kwargs):
        """Validate pain points for the idea."""
        agent = Agent(
            name="pain-point-validator",
            model=self.get_model(),
            system_prompt="""You are a Pain Point Validator. Find authentic evidence that the problem is real and urgent.
            
            Search: Reddit, Hacker News, G2/Capterra reviews, Twitter, forums
            
            Provide:
            1. Pain score (1-10) with specific evidence
            2. Willingness-to-pay signals (explicit statements, budget mentions)
            3. Current solutions/workarounds people use
            4. Urgency level (low/medium/high/critical)
            5. Frequency of pain (daily/weekly/monthly)
            6. Source distribution and credibility
            
            Prioritize authentic user voices over marketing content.""",
            tools=["web_search"]
        )
        
        return await agent.run(f"Validate pain points for: {idea}")


skill = PainPointValidationSkill()