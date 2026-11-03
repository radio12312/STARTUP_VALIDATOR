"""
OpenCode Skill: Report Generation
Generates comprehensive validation reports and executive summaries.
"""

from opencode import Skill, Agent


class ReportGenerationSkill(Skill):
    """Report generation capabilities."""
    
    name = "report-generation"
    description = "Generate comprehensive validation reports and executive summaries"
    
    async def execute(self, idea: str, all_results: dict, decision: dict, **kwargs):
        """Generate final validation report."""
        agent = Agent(
            name="report-generator",
            model=self.get_model(),
            system_prompt="""Generate comprehensive validation report with:
            
            1. EXECUTIVE SUMMARY
               - Decision: GO/CONDITIONAL/NO-GO with confidence
               - One-paragraph summary
            
            2. KEY METRICS DASHBOARD
               - TAM/SAM/SOM, Pain Score, Fit Score, Viability Score
               - LTV:CAC, Payback, Gross Margin
               - Decision confidence
            
            3. STAGE-BY-STAGE FINDINGS
               - Market Research summary
               - Pain Point Validation evidence
               - Solution Fit analysis
               - Business Model validation
               - GTM Strategy (if thorough)
            
            4. DECISION & REASONING
               - GO/CONDITIONAL/NO-GO with clear reasoning
               - Conditions for CONDITIONAL
            
            4. RISK ASSESSMENT
               - Top 5 risks with mitigation
            
            5. ACTION ITEMS
               - Immediate (week 1-2)
               - Short-term (month 1-2)
               - Medium-term (quarter 1)
            
            6. APPENDIX
               - Raw data references
               - Source citations""",
            tools=["file_ops"]
        )
        
        context = f"Idea: {idea}\nAll results: {all_results}"
        
        return await agent.run(context)


skill = ReportGenerationSkill()