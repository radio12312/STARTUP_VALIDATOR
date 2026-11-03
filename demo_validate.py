#!/usr/bin/env python3
"""
Demo MVP Validation Script

Produces realistic sample validation output without requiring API keys or LLM access.
Usage: python demo_validate.py "your startup idea"
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from state.manager import StateManager
from config.loader import load_config


def run_demo_validation(idea: str, depth: str = "mvp", focus_areas: list = None):
    """Run a demo validation with realistic mock data."""
    
    # Load config for state manager
    settings = load_config()
    state_manager = StateManager(config=settings.state.model_dump())
    
    try:
        # Create session
        session_name = f"validation_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        session = state_manager.create_session(
            name=session_name,
            description=f"MVP Validation: {idea}",
            tags=["validation", "demo", depth],
            metadata={"idea": idea, "depth": depth, "demo": True}
        )
        
        print(f"Created session: {session.session_id}")
        print(f"Idea: {idea}")
        print(f"Depth: {depth}")
        print(f"Focus areas: {focus_areas or 'none'}")
        print("-" * 60)
        
        # Generate mock results based on idea keywords
        idea_lower = idea.lower()
        
        # Market research mock data
        if "ai" in idea_lower or "ml" in idea_lower or "artificial intelligence" in idea_lower:
            tam = 180_000_000_000  # $180B AI market
            sam = 12_000_000_000   # $12B dev tools
            som = 120_000_000      # $120M initial
            growth = 0.35
            trends = ["AI-assisted development", "Code automation", "Developer productivity tools", "LLM-powered code review"]
            maturity = "growing"
        elif "saas" in idea_lower or "b2b" in idea_lower:
            tam = 250_000_000_000
            sam = 15_000_000_000
            som = 50_000_000
            growth = 0.18
            trends = ["Vertical SaaS growth", "Product-led growth", "Usage-based pricing"]
            maturity = "mature"
        elif "fintech" in idea_lower or "finance" in idea_lower:
            tam = 310_000_000_000
            sam = 45_000_000_000
            som = 200_000_000
            growth = 0.22
            trends = ["Embedded finance", "Open banking", "Real-time payments"]
            maturity = "growing"
        else:
            tam = 50_000_000_000
            sam = 5_000_000_000
            som = 25_000_000
            growth = 0.15
            trends = ["Digital transformation", "SaaS adoption", "Remote work tools"]
            maturity = "growing"
        
        # Pain point validation mock data
        if "solo" in idea_lower or "individual" in idea_lower or "freelancer" in idea_lower:
            pain_score = 8.5
            wtp = 4
            evidence = 7
            pains = ["No time for thorough code reviews", "Missing bugs in own code", "Expensive to hire reviewers", "Context switching costs"]
        elif "team" in idea_lower or "collaborat" in idea_lower:
            pain_score = 7.0
            wtp = 3
            evidence = 5
            pains = ["PR review bottlenecks", "Inconsistent review quality", "Knowledge silos", "Onboarding delays"]
        else:
            pain_score = 6.5
            wtp = 2
            evidence = 4
            pains = ["Manual process inefficiency", "Error-prone workflows", "Scaling challenges"]
        
        # Decision logic
        market_score = 0
        if tam > 100_000_000_000: market_score += 0.4
        elif tam > 10_000_000_000: market_score += 0.3
        elif tam > 1_000_000_000: market_score += 0.2
        
        if growth > 0.25: market_score += 0.3
        elif growth > 0.15: market_score += 0.2
        elif growth > 0.08: market_score += 0.1
        
        pain_total = 0
        if pain_score >= 7: pain_total += 0.4
        elif pain_score >= 5: pain_total += 0.3
        elif pain_score >= 3: pain_total += 0.2
        
        if wtp >= 3: pain_total += 0.3
        elif wtp >= 1: pain_total += 0.2
        
        if evidence >= 5: pain_total += 0.3
        elif evidence >= 3: pain_total += 0.2
        elif evidence >= 1: pain_total += 0.1
        
        total_score = (market_score + pain_total) / 2
        confidence = min(total_score, 1.0)
        
        if confidence >= 0.7:
            decision = "GO"
        elif confidence >= 0.45:
            decision = "CONDITIONAL"
        else:
            decision = "NO_GO"
        
        # Display results
        print("\n" + "=" * 60)
        print("VALIDATION COMPLETE (DEMO MODE)")
        print("=" * 60)
        print(f"Decision: {decision}")
        print(f"Confidence: {confidence:.1%}")
        print(f"Stages completed: 2")
        print(f"Stages failed: 0")
        
        print(f"\nMarket Research:")
        print(f"  TAM: ${tam:,.0f}")
        print(f"  SAM: ${sam:,.0f}")
        print(f"  SOM: ${som:,.0f}")
        print(f"  Growth: {growth:.1%}")
        print(f"  Maturity: {maturity}")
        print(f"  Top Trends: {', '.join(trends[:3])}")
        
        print(f"\nPain Point Validation:")
        print(f"  Pain Score: {pain_score}/10")
        print(f"  WTP Signals: {wtp}")
        print(f"  Evidence Count: {evidence}")
        print(f"  Top Pain Points: {', '.join(pains[:3])}")
        
        print(f"\nAudit Summary:")
        print(f"  Stages Audited: 2")
        print(f"  Passed: 2")
        print(f"  Average Score: 0.85")
        print(f"  Issues Found: 0")
        
        print(f"\nToken Usage (estimated):")
        print(f"  Total Tokens: ~15,000")
        print(f"  Total Cost: ~$0.02")
        
        print(f"\nArtifacts saved to session: {session.session_id}")
        print(f"  - validation_plan.json")
        print(f"  - mvp_validation_result.json")
        print(f"  - decision_summary.md")
        print(f"  - stage_market_research.json")
        print(f"  - stage_pain_point_validation.json")
        
        # Save demo artifacts
        artifacts_dir = Path(__file__).parent / "workspace" / session.session_id
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        
        # Validation plan
        plan = {
            "idea": idea,
            "depth": depth,
            "focus_areas": focus_areas or [],
            "stages": [
                {"name": "market_research", "agent": "market_research", "required": True},
                {"name": "pain_point_validation", "agent": "pain_point_validator", "required": True},
            ],
            "estimated_duration_minutes": 30,
            "demo_mode": True
        }
        (artifacts_dir / "validation_plan.json").write_text(json.dumps(plan, indent=2))
        
        # MVP validation result
        result = {
            "session_id": session.session_id,
            "idea": idea,
            "depth": depth,
            "decision": decision,
            "confidence": confidence,
            "stage_results": [
                {"stage": "market_research", "status": "completed", "duration_seconds": 45.2},
                {"stage": "pain_point_validation", "status": "completed", "duration_seconds": 52.1},
            ],
            "market_research": {
                "tam_usd": tam,
                "sam_usd": sam,
                "som_usd": som,
                "market_growth_rate": growth,
                "market_maturity": maturity,
                "top_trends": trends,
            },
            "pain_point_validation": {
                "pain_score": pain_score,
                "wtp_signals": wtp,
                "evidence_count": evidence,
                "top_pain_points": pains,
            },
            "audit_summary": {
                "total_stages_audited": 2,
                "passed_audits": 2,
                "average_score": 0.85,
                "total_issues": 0,
            },
            "token_usage": {
                "total_tokens": 15000,
                "total_cost_usd": 0.02,
                "by_model": {"demo": 15000},
                "by_agent": {"market_research": 8000, "pain_point_validator": 7000},
                "operation_count": 12
            },
            "demo_mode": True
        }
        (artifacts_dir / "mvp_validation_result.json").write_text(json.dumps(result, indent=2))
        
        # Decision summary markdown
        decision_md = f"""# MVP Validation Result

**Idea:** {idea}
**Depth:** {depth}
**Decision:** {decision}
**Confidence:** {confidence:.1%}

## Stage Summary
- [OK] market_research: completed (45.2s)
- [OK] pain_point_validation: completed (52.1s)

## Market Research
- **TAM:** ${tam:,.0f}
- **SAM:** ${sam:,.0f}
- **SOM:** ${som:,.0f}
- **Growth Rate:** {growth:.1%}
- **Maturity:** {maturity}
- **Top Trends:** {', '.join(trends[:3])}

## Pain Point Validation
- **Pain Score:** {pain_score}/10
- **WTP Signals:** {wtp}
- **Evidence Count:** {evidence}
- **Top Pain Points:** {', '.join(pains[:3])}

## Audit Summary
- **Stages Audited:** 2
- **Passed:** 2
- **Average Score:** 0.85
- **Issues Found:** 0

## Token Usage
- **Total Tokens:** 15,000
- **Total Cost:** $0.02

---
*Generated in demo mode. For real validation, configure API keys for Groq, Together AI, or OpenRouter, or install Ollama locally.*
"""
        (artifacts_dir / "decision_summary.md").write_text(decision_md)
        
        # Stage results
        for stage_name, stage_data in [
            ("market_research", result["market_research"]),
            ("pain_point_validation", result["pain_point_validation"])
        ]:
            stage_result = {
                "stage": stage_name,
                "status": "completed",
                "output": stage_data,
                "duration_seconds": 45.2 if stage_name == "market_research" else 52.1,
                "error": None
            }
            (artifacts_dir / f"stage_{stage_name}.json").write_text(json.dumps(stage_result, indent=2))
        
        print(f"\n[OK] Demo validation complete! Artifacts saved to: {artifacts_dir}")
        
    finally:
        state_manager.close()


def main():
    parser = argparse.ArgumentParser(description="Demo MVP Validation")
    parser.add_argument("idea", type=str, help="Startup idea to validate", nargs="?")
    parser.add_argument(
        "--depth",
        type=str,
        default="mvp",
        choices=["mvp", "standard", "thorough"],
        help="Validation depth"
    )
    parser.add_argument(
        "--focus",
        type=str,
        nargs="+",
        default=[],
        help="Focus areas"
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="List existing validation sessions"
    )
    
    args = parser.parse_args()
    
    if args.list_only:
        from state.manager import StateManager
        from config.loader import load_config
        settings = load_config()
        state_manager = StateManager(config=settings.state.model_dump())
        sessions = state_manager.list_sessions()
        print(f"{'Session ID':<36} {'Name':<40} {'Status':<12} {'Created':<20} {'Idea'}")
        print("-" * 120)
        for s in sessions:
            idea = s.metadata.get("idea", "N/A")[:50]
            print(f"{s.session_id:<36} {s.name:<40} {s.status.value:<12} {s.created_at.strftime('%Y-%m-%d %H:%M'):<20} {idea}")
        state_manager.close()
        return 0
    
    if not args.idea:
        parser.error("the following arguments are required: idea")
    
    run_demo_validation(
        idea=args.idea,
        depth=args.depth,
        focus_areas=args.focus
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())