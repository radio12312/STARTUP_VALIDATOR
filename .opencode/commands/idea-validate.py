"""
OpenCode Command: /idea-validate (Token-Optimized)
Validate a startup idea through multi-agent pipeline.
"""

from typing import Optional
from enum import Enum
from opencode import Command
import json


class ValidationDepth(str, Enum):
    MVP = "mvp"
    STANDARD = "standard"
    THOROUGH = "thorough"


class IdeaValidateCommand(Command):
    """Validate a startup idea through multi-agent pipeline (token-optimized)."""
    
    name = "idea-validate"
    description = "Validate a startup idea through multi-agent pipeline"
    usage = "/idea-validate \"your startup idea\" [--depth mvp|standard|thorough]"
    
    async def execute(self, idea: str, depth: ValidationDepth = ValidationDepth.MVP, **kwargs):
        """Run the validation pipeline on the idea."""
        
        if not idea:
            idea = await self.ask("What's your startup idea?")
        
        self.display(f"🔍 Validating: {idea}")
        self.display(f"📊 Depth: {depth.value}")
        
        # Create session for tracking
        session = self.create_session(f"validation_{depth.value}")
        
        # Run validation stages based on depth
        results = {}
        
        # Import optimized agents
        from ..agents.market_research import MarketResearchAgent
        from ..agents.pain_point_validator import PainPointValidatorAgent
        from ..agents.solution_fit_analyzer import SolutionFitAnalyzerAgent
        from ..agents.business_model_validator import BusinessModelValidatorAgent
        from ..agents.gtm_strategist import GTMStrategistAgent
        from ..agents.report_generator import ReportGeneratorAgent
        
        # STAGE 1: Market Research (always runs)
        self.display("📈 Stage 1: Market Research...")
        market_agent = MarketResearchAgent()
        results["market"] = await market_agent.run(idea)
        self.display(f"   TAM: ${results['market'].get('tam_usd', 0):,.0f} | Growth: {results['market'].get('growth_rate', 0):.1%}")
        
        # STAGE 2: Pain Point Validation (always runs)
        self.display("🎯 Stage 2: Pain Point Validation...")
        pain_agent = PainPointValidatorAgent()
        results["pain"] = await pain_agent.run(idea)
        self.display(f"   Pain: {results['pain'].get('pain_score', 0)}/10 | WTP: {results['pain'].get('wtp_signals', 0)} signals")
        
        if depth != ValidationDepth.MVP:
            # STAGE 3: Solution Fit Analysis
            self.display("🔧 Stage 3: Solution Fit Analysis...")
            solution_agent = SolutionFitAnalyzerAgent()
            results["solution"] = await solution_agent.run(idea, results["pain"])
            self.display(f"   Fit: {results['solution'].get('fit_score', 0)}/10 | Feasibility: {results['solution'].get('feasibility_score', 0)}/10")
            
            # STAGE 4: Business Model Validation
            self.display("💰 Stage 4: Business Model Validation...")
            business_agent = BusinessModelValidatorAgent()
            results["business"] = await business_agent.run(idea, results["market"], results["solution"])
            ue = results["business"].get("unit_economics", {})
            self.display(f"   LTV:CAC: {ue.get('ltv_cac_ratio', 0):.1f}x | Payback: {ue.get('payback_months', 0):.1f}mo | Margin: {ue.get('gross_margin', 0):.0%}")
            
            if depth == ValidationDepth.THOROUGH:
                # STAGE 5: GTM Strategy
                self.display("🚀 Stage 5: GTM Strategy...")
                gtm_agent = GTMStrategistAgent()
                results["gtm"] = await gtm_agent.run(idea, results)
                self.display(f"   Channels: {len(results['gtm'].get('channels', []))} | LTV:CAC: {results['gtm'].get('benchmarks', {}).get('ltv_cac', 0):.1f}x")
                
                # STAGE 6: Report Generation
                self.display("📄 Stage 6: Generating Report...")
                report_agent = ReportGeneratorAgent()
                
                # Make decision first
                decision = self.make_decision(results, depth)
                
                # Generate report
                results["report"] = await ReportGeneratorAgent().run(
                    idea, 
                    {k: v for k, v in results.items() if k != "report"}, 
                    {"decision": decision["decision"], "confidence": decision["confidence"], "scores": decision["scores"]}
                )
                self.display("   Report generated")
        
        # Make decision
        decision = self.make_decision(results, depth)
        
        # Display results
        self.display_results(decision, results, depth)
        
        # Save to session
        session.save(results)
        
        return decision
    
    def make_decision(self, results: dict, depth: ValidationDepth):
        """Make Go/Conditional/No-Go decision (mathematical)."""
        scores = {}
        
        market = results.get("market", {})
        tam = market.get("tam_usd", 0)
        growth = market.get("growth_rate", 0)
        scores["market"] = min(10, (tam / 100_000_000) * 3 + growth * 20 + 2)
        
        pain = results.get("pain", {})
        scores["pain"] = pain.get("pain_score", 0)
        
        solution = results.get("solution", {})
        scores["solution"] = solution.get("fit_score", 0)
        
        business = results.get("business", {})
        ue = business.get("unit_economics", {})
        # Business score from unit economics
        biz_score = 0
        if ue.get("ltv_cac_ratio", 0) >= 3: biz_score += 4
        elif ue.get("ltv_cac_ratio", 0) >= 1.5: biz_score += 2
        if ue.get("payback_months", 100) <= 12: biz_score += 3
        elif ue.get("payback_months", 100) <= 18: biz_score += 1.5
        if ue.get("gross_margin", 0) >= 0.7: biz_score += 3
        elif ue.get("gross_margin", 0) >= 0.5: biz_score += 1.5
        scores["business"] = min(10, biz_score)
        
        # GTM score for thorough
        if "gtm" in results:
            gtm = results["gtm"]
            acq = gtm.get("acquisition_model", {})
            gtm_score = min(10, (acq.get("ltv_cac_ratio", 0) * 2) + max(0, 12 - acq.get("payback_months", 100)) * 0.5 + 3)
            scores["gtm"] = gtm_score
        
        # Weighted average
        weights = {"market": 0.2, "pain": 0.25, "solution": 0.2, "business": 0.2, "gtm": 0.15}
        available = {k: v for k, v in weights.items() if k in scores}
        total_w = sum(available.values())
        weighted = sum(scores[k] * available[k] for k in available) / total_w if total_w > 0 else 5
        
        if weighted >= 7:
            decision = "GO"
        elif weighted >= 4.5:
            decision = "CONDITIONAL"
        else:
            decision = "NO_GO"
        
        return {
            "decision": decision,
            "confidence": weighted / 10,
            "scores": scores,
            "reasoning": self.get_reasoning(decision, scores)
        }
    
    def get_reasoning(self, decision: str, scores: dict):
        if decision == "GO":
            return "Strong validation across all dimensions. Proceed with execution."
        elif decision == "CONDITIONAL":
            return f"Mixed signals. Address weak areas: {[k for k,v in scores.items() if v < 5]}"
        return "Insufficient validation. Fundamental issues with market, pain, or business model."
    
    def display_results(self, decision: dict, results: dict, depth: ValidationDepth):
        """Display validation results."""
        self.display(f"\n{'='*50}")
        self.display(f"🎯 DECISION: {decision['decision']} ({decision['confidence']:.0%} confidence)")
        self.display(f"{'='*50}")
        
        for stage, score in decision["scores"].items():
            emoji = "✅" if score >= 7 else "⚠️" if score >= 5 else "❌"
            self.display(f"  {emoji} {stage.title()}: {score:.1f}/10")
        
        self.display(f"\n📝 {decision['reasoning']}")
        
        if depth != ValidationDepth.MVP:
            self.display(f"\n📄 Full report saved to session")


command = IdeaValidateCommand()