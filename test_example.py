#!/usr/bin/env python3
"""
Test script to run the startup validator with a concrete example
and capture all stage outputs for documentation.
"""

import asyncio
import json
import sys
import time
from datetime import datetime

# Add the plugin path
import sys
sys.path.insert(0, '.opencode')

from agents.market_research import MarketResearchAgent
from agents.pain_point_validator import PainPointValidatorAgent
from agents.solution_fit_analyzer import SolutionFitAnalyzerAgent
from agents.business_model_validator import BusinessModelValidatorAgent
from agents.gtm_strategist import GTMStrategistAgent
from agents.report_generator import ReportGeneratorAgent
from agents.supervisor import SupervisorAgent


# Test idea
TEST_IDEA = "AI-powered code review tool that automatically detects bugs, security vulnerabilities, and style issues in pull requests, integrating with GitHub/GitLab/Bitbucket"

async def run_test():
    """Run the full validation pipeline with timing and capture all outputs."""
    print("=" * 80)
    print("STARTUP VALIDATOR - TEST RUN")
    print("=" * 80)
    print(f"Test Idea: {TEST_IDEA}")
    print(f"Started: {datetime.now().isoformat()}")
    print()
    
    start_total = time.time()
    results = {}
    
    # Initialize agents
    market_agent = MarketResearchAgent()
    pain_agent = PainPointValidatorAgent()
    solution_agent = SolutionFitAnalyzerAgent()
    business_agent = BusinessModelValidatorAgent()
    gtm_agent = GTMStrategistAgent()
    report_agent = ReportGeneratorAgent()
    
    # STAGE 1: Market Research
    print("\n" + "="*60)
    print("STAGE 1: MARKET RESEARCH")
    print("="*60)
    start = time.time()
    results["market"] = await market_agent.run(TEST_IDEA)
    elapsed = time.time() - start
    print(f"✓ Completed in {elapsed:.1f}s")
    print(f"  TAM: ${results['market'].get('tam_usd', 0):,.0f}")
    print(f"  SAM: ${results['market'].get('sam_usd', 0):,.0f}")
    print(f"  SOM: ${results['market'].get('som_usd', 0):,.0f}")
    print(f"  Growth: {results['market'].get('growth_rate', 0):.1%}")
    print(f"  Competitors: {len(results['market'].get('competitors', []))}")
    print(f"  Sources: {len(results['market'].get('sources', []))}")
    
    # STAGE 2: Pain Point Validation
    print("\n" + "="*60)
    print("STAGE 2: PAIN POINT VALIDATION")
    print("="*60)
    start = time.time()
    results["pain"] = await pain_agent.run(TEST_IDEA)
    elapsed = time.time() - start
    print(f"✓ Completed in {elapsed:.1f}s")
    print(f"  Pain Score: {results['pain'].get('pain_score', 0)}/10")
    print(f"  WTP Signals: {results['pain'].get('wtp_signals', 0)}")
    print(f"  Evidence Count: {results['pain'].get('evidence_count', 0)}")
    print(f"  Urgency: {results['pain'].get('urgency', 'N/A')}")
    print(f"  Frequency: {results['pain'].get('frequency', 'N/A')}")
    print(f"  Evidence items: {len(results['pain'].get('evidence', []))}")
    print(f"  Sources: {len(results['pain'].get('sources', []))}")
    
    # STAGE 3: Solution Fit
    print("\n" + "="*60)
    print("STAGE 3: SOLUTION FIT ANALYSIS")
    print("="*60)
    start = time.time()
    results["solution"] = await solution_agent.run(TEST_IDEA, results["pain"])
    elapsed = time.time() - start
    print(f"✓ Completed in {elapsed:.1f}s")
    print(f"  Fit Score: {results['solution'].get('fit_score', 0)}/10")
    print(f"  Feasibility: {results['solution'].get('feasibility_score', 0)}/10")
    print(f"  Complexity: {results['solution'].get('complexity', 'N/A')}")
    print(f"  MVP Features: {len(results['solution'].get('mvp_features', []))}")
    print(f"  Differentiators: {len(results['solution'].get('differentiators', []))}")
    print(f"  Risks: {len(results['solution'].get('technical_risks', []))}")
    
    # STAGE 4: Business Model
    print("\n" + "="*60)
    print("STAGE 4: BUSINESS MODEL VALIDATION")
    print("="*60)
    start = time.time()
    results["business"] = await business_agent.run(
        TEST_IDEA, 
        results["market"], 
        results["solution"]
    )
    elapsed = time.time() - start
    print(f"✓ Completed in {elapsed:.1f}s")
    ue = results["business"].get("unit_economics", {})
    print(f"  LTV:CAC: {ue.get('ltv_cac_ratio', 0):.1f}x")
    print(f"  Payback: {ue.get('payback_months', 0):.1f} months")
    print(f"  Gross Margin: {ue.get('gross_margin', 0):.0%}")
    print(f"  Payback OK: {results['business'].get('benchmarks', {}).get('payback_ok', False)}")
    print(f"  Margin OK: {results['business'].get('benchmarks', {}).get('margin_ok', False)}")
    print(f"  LTV:CAC OK: {results['business'].get('benchmarks', {}).get('ltv_cac_ok', False)}")
    print(f"  12mo Revenue: ${results['business'].get('projections', {}).get('month_12', {}).get('revenue', 0):,.0f}")
    print(f"  24mo Revenue: ${results['business'].get('projections', {}).get('month_24', {}).get('revenue', 0):,.0f}")
    print(f"  36mo Revenue: ${results['business'].get('projections', {}).get('month_36', {}).get('revenue', 0):,.0f}")
    
    # STAGE 5: GTM Strategy
    print("\n" + "="*60)
    print("STAGE 5: GTM STRATEGY")
    print("="*60)
    start = time.time()
    all_results = {k: v for k, v in results.items() if k != "report"}
    results["gtm"] = await gtm_agent.run(TEST_IDEA, all_results)
    elapsed = time.time() - start
    print(f"✓ Completed in {elapsed:.1f}s")
    gtm = results["gtm"]
    channels = gtm.get("channels", [])
    print(f"  Channels: {len(channels)}")
    for ch in channels:
        print(f"  - {ch.get('channel', 'N/A')}: CAC=${ch.get('cac_estimate', 0):,.0f}, priority={ch.get('priority', 'N/A')}")
    launch = gtm.get("launch", {})
    phases = launch.get("phases", [])
    print(f"  Launch phases: {len(phases)}")
    for p in phases:
        print(f"  - {p.get('name', 'N/A')}: {p.get('duration_weeks', 0)} weeks")
    bm = gtm.get("benchmarks", {})
    print(f"  LTV:CAC: {bm.get('ltv_cac', 0):.1f}x")
    print(f"  Payback: {bm.get('payback_months', 0):.1f}mo")
    
    # DECISION ENGINE
    print("\n" + "="*60)
    print("DECISION ENGINE")
    print("="*60)
    from .opencode.commands.idea_validate import IdeaValidateCommand, ValidationDepth
    
    class TestCommand:
        def make_decision(self, results, depth):
            from .opencode.commands.idea_validate import IdeaValidateCommand
            cmd = IdeaValidateCommand()
            return cmd.make_decision(results, ValidationDepth.STANDARD)
        
        def get_reasoning(self, decision, scores):
            from .opencode.commands.idea_validate import IdeaValidateCommand
            cmd = IdeaValidateCommand()
            return cmd.get_reasoning(decision, scores)
    
    test_cmd = TestCommand()
    decision = test_cmd.make_decision(
        {k: v for k, v in results.items() if k != "report"},
        ValidationDepth.STANDARD
    )
    
    print(f"\n🎯 DECISION: {decision['decision']} ({decision['confidence']:.0%} confidence)")
    print("Scores:")
    for stage, score in decision["scores"].items():
        emoji = "✅" if score >= 7 else "⚠️" if score >= 5 else "❌"
        print(f"  {emoji} {stage.title()}: {score:.1f}/10")
    print(f"Reasoning: {decision['reasoning']}")
    
    # Total time
    total_time = time.time() - start_total
    print(f"\n{'='*60}")
    print(f"TOTAL TIME: {total_time:.1f}s")
    print(f"{'='*60}")
    
    return {
        "test_idea": TEST_IDEA,
        "timestamp": datetime.now().isoformat(),
        "total_time_seconds": total_time,
        "results": results,
        "decision": decision,
        "stage_times": {}
    }


if __name__ == "__main__":
    result = asyncio.run(run_test())
    
    # Save test results
    with open("test_results.json", "w") as f:
        # Convert non-serializable objects
        def default_serializer(obj):
            if hasattr(obj, '__dict__'):
                return obj.__dict__
            return str(obj)
        json.dump(result, f, indent=2, default=default_serializer)
    
    print("\n✅ Test results saved to test_results.json")