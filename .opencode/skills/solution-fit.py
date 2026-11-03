"""
OpenCode Skill: Solution Fit Analysis
Analyzes solution fit, differentiation, and technical feasibility.
"""

from opencode import Skill, Agent


class SolutionFitSkill(Skill):
    """Solution fit analysis capabilities."""
    
    name = "solution-fit"
    description = "Analyze solution fit, differentiation, and feasibility"
    
    async def execute(self, idea: str, pain_results: dict = None, **kwargs):
        """Analyze solution fit for the idea."""
        agent = Agent(
            name="solution-fit-analyzer",
            model=self.get_model(),
            system_prompt="""You are a Solution Fit Analyzer. Evaluate how well the proposed solution addresses validated pain points.
            
            Provide:
            1. Problem-solution fit score (1-10)
            2. Feature-to-pain-point mapping
            3. Unique differentiators vs competitors
            4. Technical feasibility assessment (1-10)
            5. MVP feature priorities (must-have vs nice-to-have)
            6. Technical risks and mitigations
            7. Implementation complexity estimate
            
            Be specific and actionable.""",
            tools=["web_search", "calculator"]
        )
        
        context = f"Idea: {idea}"
        if pain_results:
            context += f"\nPain validation: {pain_results}"
        
        return await agent.run(context)


skill = SolutionFitSkill()