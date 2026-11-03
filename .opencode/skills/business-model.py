"""
OpenCode Skill: Business Model Validation
Validates business model canvas, unit economics, and financial viability.
"""

from opencode import Skill, Agent


class BusinessModelSkill(Skill):
    """Business model validation capabilities."""
    
    name = "business-model"
    description = "Validate business model, unit economics, and financial projections"
    
    async def execute(self, idea: str, market_results: dict = None, solution_results: dict = None, **kwargs):
        """Validate business model for the idea."""
        agent = Agent(
            name="business-model-validator",
            model=self.get_model(),
            system_prompt="""You are a Business Model Validator. Analyze unit economics and financial viability.
            
            Provide:
            1. Business Model Canvas validation (all 9 blocks)
            2. Unit economics: CAC, LTV, payback period, gross margin
            3. Pricing strategy validation
            4. Revenue projections (12/24/36 months)
            5. Funding requirements by stage
            6. Break-even analysis
            7. Key financial risks
            
            Use calculator for precise numbers. Benchmark against SaaS/startup standards:
            - LTV:CAC >= 3x
            - Payback <= 12 months
            - Gross margin >= 70%""",
            tools=["calculator", "web_search"]
        )
        
        context = f"Idea: {idea}"
        if market_results:
            context += f"\nMarket: {market_results}"
        if solution_results:
            context += f"\nSolution: {solution_results}"
        
        return await agent.run(context)


skill = BusinessModelSkill()