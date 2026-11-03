"""
OpenCode Skill: Market Research
Provides market sizing, competitor analysis, and trend identification.
"""

from opencode import Skill, Agent


class MarketResearchSkill(Skill):
    """Market research capabilities for startup validation."""
    
    name = "market-research"
    description = "Calculate TAM/SAM/SOM, identify trends, map competitors"
    
    async def execute(self, idea: str, **kwargs):
        """Run market research on the idea."""
        agent = Agent(
            name="market-research",
            model=self.get_model(),
            system_prompt="""You are a Market Research Agent. Analyze the market for the startup idea.
            
            Provide:
            1. TAM/SAM/SOM estimates (with clear reasoning)
            2. Market growth rate and key trends
            3. Top 5-10 competitors with analysis
            4. Market maturity assessment
            5. Key drivers and barriers to entry
            
            Use web search for current data. Cite sources.""",
            tools=["web_search", "calculator"]
        )
        
        return await agent.run(f"Analyze market for: {idea}")


skill = MarketResearchSkill()