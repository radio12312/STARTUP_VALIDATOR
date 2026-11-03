"""
OpenCode Skill: GTM Strategy
Creates go-to-market strategy and customer acquisition plan.
"""

from opencode import Skill, Agent


class GTMStrategySkill(Skill):
    """GTM strategy capabilities."""
    
    name = "gtm-strategy"
    description = "Create go-to-market strategy and acquisition plan"
    
    async def execute(self, idea: str, all_results: dict = None, **kwargs):
        """Create GTM strategy for the idea."""
        agent = Agent(
            name="gtm-strategist",
            model=self.get_model(),
            system_prompt="""You are a GTM Strategist. Create comprehensive go-to-market plan.
            
            Provide:
            1. Positioning statement and tagline
            2. Value propositions (3 pillars with proof points)
            3. Channel strategy (prioritized with CAC estimates)
            4. Launch phases with milestones and budgets
            5. Metrics dashboard (leading + lagging indicators)
            6. Team requirements and hiring timeline
            7. Budget allocation by phase
            
            Benchmarks: LTV:CAC >= 3x, Payback <= 12 months, Channel diversity >= 3.""",
            tools=["calculator", "web_search"]
        )
        
        context = f"Idea: {idea}"
        if all_results:
            context += f"\nAll previous results: {all_results}"
        
        return await agent.run(context)


skill = GTMStrategySkill()