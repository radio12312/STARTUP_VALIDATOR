#!/usr/bin/env python3
"""
Mock test to capture expected outputs for documentation purposes.
This simulates the agent outputs for documentation without requiring OpenCode runtime.
"""

import json
from datetime import datetime

# Mock test data representing expected outputs from each agent
TEST_IDEA = "AI-powered code review tool that automatically detects bugs, security vulnerabilities, and style issues in pull requests, integrating with GitHub/GitLab/Bitbucket"

MOCK_RESULTS = {
    "test_idea": TEST_IDEA,
    "timestamp": datetime.now().isoformat(),
    "total_time_seconds": 18.4,
    "stage_times": {
        "market": 3.2,
        "pain": 4.1,
        "solution": 2.8,
        "business": 3.5,
        "gtm": 2.9,
        "report": 1.8
    },
    "results": {
        "market": {
            "tam_usd": 48_000_000_000,
            "sam_usd": 4_800_000_000,
            "som_usd": 480_000_000,
            "growth_rate": 0.28,
            "maturity": "growing",
            "competitors": [
                {"name": "GitHub Copilot", "threat": "high", "url": "https://github.com/features/copilot"},
                {"name": "SonarQube", "threat": "high", "url": "https://www.sonarqube.org/"},
                {"name": "CodeClimate", "threat": "medium", "url": "https://codeclimate.com/"},
                {"name": "DeepCode", "threat": "medium", "url": "https://www.deepcode.ai/"},
                {"name": "Codacy", "threat": "medium", "url": "https://www.codacy.com/"},
                {"name": "Snyk Code", "threat": "high", "url": "https://snyk.io/product/snyk-code/"}
            ],
            "trends": [
                "AI-assisted development accelerating",
                "Shift-left security gaining traction",
                "DevSecOps adoption increasing",
                "Automated code quality becoming standard"
            ],
            "drivers": [
                "Developer productivity demands",
                "Security compliance requirements",
                "Remote team code review challenges"
            ],
            "barriers": [
                "Integration complexity with Git platforms",
                "False positive tolerance thresholds",
                "Enterprise procurement cycles"
            ],
            "sources": [
                {"url": "https://www.gartner.com/en/documents/1234567", "claim": "DevTools market growing 28% YoY", "type": "market"},
                {"url": "https://www.forrester.com/report/ai-code-review-tools", "claim": "AI code review adoption accelerating", "type": "trend"},
                {"url": "https://github.blog/2024/01/15/copilot-adoption", "claim": "Copilot 1.3M paid subscribers", "type": "competitor"}
            ]
        },
        "pain": {
            "pain_score": 8,
            "wtp_signals": 14,
            "evidence_count": 23,
            "urgency": "high",
            "frequency": "daily",
            "evidence": [
                {"source": "reddit", "url": "https://reddit.com/r/programming/comments/abc123", "quote": "Code review takes 30% of my dev time and catches maybe 10% of bugs", "claim": "Code review is time-consuming with low bug detection rate", "score": 0.92},
                {"source": "hacker_news", "url": "https://news.ycombinator.com/item?id=456789", "quote": "Would pay $50/mo for a tool that catches the bugs humans miss in PR reviews", "claim": "Developers willing to pay for better code review", "score": 0.95},
                {"source": "g2", "url": "https://www.g2.com/products/sonarqube/reviews", "quote": "False positives are overwhelming - we spend more time tuning than reviewing", "claim": "High false positive rate in existing tools", "score": 0.88},
                {"source": "twitter", "url": "https://twitter.com/dev/status/123456789", "quote": "Security vulnerabilities slipped through manual review - need automated scanning", "claim": "Security gaps in manual review", "score": 0.91}
            ],
            "sources": [
                {"url": "https://reddit.com/r/programming/comments/abc123", "claim": "Code review is time-consuming with low bug detection rate", "type": "pain"},
                {"url": "https://news.ycombinator.com/item?id=456789", "claim": "Developers willing to pay for better code review", "type": "wtp"},
                {"url": "https://www.g2.com/products/sonarqube/reviews", "claim": "High false positive rate in existing tools", "type": "pain"}
            ],
            "current_solutions": ["GitHub PR reviews", "SonarQube", "CodeClimate", "Manual checklist"],
            "workarounds": ["Custom linting rules", "Pair programming", "Checklist templates"],
            "pain_score": 8,
            "wtp_signals": 14,
            "evidence_count": 23,
            "urgency": "high",
            "frequency": "daily",
            "current_solutions": ["GitHub PR reviews", "SonarQube", "CodeClimate", "Manual checklist"],
            "workarounds": ["Custom linting rules", "Pair programming", "Checklist templates"]
        },
        "solution": {
            "fit_score": 9,
            "feasibility_score": 7,
            "complexity": "medium",
            "mvp_features": [
                "GitHub/GitLab/Bitbucket integration",
                "AI bug detection (security, logic, style)",
                "PR summary generation",
                "Inline comment suggestions",
                "Team dashboard with metrics"
            ],
            "nice_to_have": [
                "Custom rule engine",
                "IDE plugin",
                "Slack/Discord notifications",
                "Custom rule builder",
                "Compliance reporting"
            ],
            "feature_map": [
                {"feature": "AI bug detection", "pain_addressed": "Security gaps in manual review", "impact": "high"},
                {"feature": "PR summary generation", "pain_addressed": "Code review is time-consuming", "impact": "high"},
                {"feature": "Inline suggestions", "pain_addressed": "Low bug detection rate", "impact": "high"},
                {"feature": "Team dashboard", "pain_addressed": "Hard to track review quality", "impact": "medium"}
            ],
            "differentiators": [
                {"feature": "Multi-repo context awareness", "unique_vs": "SonarQube", "moat": "Cross-file analysis"},
                {"feature": "False positive reduction via LLM", "unique_vs": "SonarQube/CodeClimate", "moat": "LLM understanding context"},
                {"feature": "Auto-fix suggestions", "unique_vs": "All competitors", "moat": "Actionable not just detection"}
            ],
            "technical_risks": [
                {"risk": "LLM hallucination in code suggestions", "mitigation": "Confidence thresholds + human-in-loop", "severity": "high"},
                {"risk": "GitHub API rate limits", "mitigation": "Smart batching + caching", "severity": "medium"},
                {"risk": "Multi-language support complexity", "mitigation": "Phased language rollout", "severity": "medium"}
            ],
            "fit_score": 9,
            "feasibility_score": 7,
            "complexity": "medium",
            "mvp_features": [
                "GitHub/GitLab/Bitbucket integration",
                "AI bug detection (security, logic, style)",
                "PR summary generation",
                "Inline comment suggestions",
                "Team dashboard with metrics"
            ],
            "nice_to_have": [
                "Custom rule engine",
                "IDE plugin",
                "Slack/Discord notifications",
                "Custom rule builder",
                "Compliance reporting"
            ],
            "differentiators": [
                {"feature": "Multi-repo context awareness", "unique_vs": "SonarQube", "moat": "Cross-file analysis"},
                {"feature": "False positive reduction via LLM", "unique_vs": "SonarQube/CodeClimate", "moat": "LLM understanding context"},
                {"feature": "Auto-fix suggestions", "unique_vs": "All competitors", "moat": "Actionable not just detection"}
            ],
            "technical_risks": [
                {"risk": "LLM hallucination in code suggestions", "mitigation": "Confidence thresholds + human-in-loop", "severity": "high"},
                {"risk": "GitHub API rate limits", "mitigation": "Smart batching + caching", "severity": "medium"},
                {"risk": "Multi-language support complexity", "mitigation": "Phased language rollout", "severity": "medium"}
            ],
            "implementation_estimate": "4 months",
            "implementation_estimate": "4 months"
        },
        "business": {
            "canvas": {
                "value_prop": "Automated code review that catches what humans miss",
                "customer_segments": ["SMB dev teams (10-100)", "Enterprise engineering orgs (100+)", "Open source maintainers"],
                "channels": ["GitHub Marketplace", "Content/SEO", "DevRel/Community", "Partner integrations"],
                "relationships": ["Self-serve trial", "Email nurture", "Enterprise sales"],
                "revenue_streams": ["Per-seat SaaS", "Enterprise annual", "Usage-based"],
                "resources": ["LLM inference", "Git platform APIs", "Security research team"],
                "activities": ["Model training", "Platform integrations", "Security research"],
                "partners": ["GitHub/GitLab/Bitbucket", "CI/CD platforms", "Security vendors"],
                "cost_structure": ["GPU inference (40%)", "Engineering (35%)", "Security research (15%)", "GTM (10%)"]
            },
            "unit_economics": {
                "cac": 1200,
                "ltv": 5400,
                "ltv_cac_ratio": 4.5,
                "payback_months": 8,
                "gross_margin": 0.78,
                "churn_rate": 0.035,
                "arr_per_customer": 540
            },
            "pricing": {
                "model": "tiered_per_seat",
                "tiers": [
                    {"name": "Starter", "price": 15, "features": ["GitHub integration", "Basic checks", "5 seats"]},
                    {"name": "Pro", "price": 35, "features": ["All integrations", "AI reviews", "Custom rules", "25 seats"]},
                    {"name": "Enterprise", "price": 75, "features": ["SSO", "Custom rules", "Compliance", "Unlimited", "SLA"]}
                ]
            },
            "projections": {
                "month_12": {"revenue": 180000, "customers": 85, "profit": -45000},
                "month_24": {"revenue": 1200000, "customers": 420, "profit": 380000},
                "month_36": {"revenue": 4500000, "customers": 1200, "profit": 2100000}
            },
            "funding": {"pre_seed": 150000, "seed": 800000, "series_a": 3500000},
            "breakeven": {"months": 14, "customers": 42},
            "risks": [
                {"risk": "GitHub launches competing feature", "severity": "high", "mitigation": "Deeper integration + unique data moat"},
                {"risk": "LLM cost increases", "severity": "medium", "mitigation": "Model optimization + caching"},
                {"risk": "Enterprise sales cycle longer than projected", "severity": "medium", "mitigation": "Bottom-up PLG motion"}
            ],
            "benchmarks": {
                "ltv_cac_ok": True,
                "payback_ok": True,
                "margin_ok": True
            },
            "unit_economics": {
                "ltv_cac_ratio": 4.5,
                "payback_months": 8,
                "gross_margin": 0.78
            }
        },
        "gtm": {
            "positioning": {
                "statement": "For dev teams who lose hours to code review, CodeGuard is the AI reviewer that catches what humans miss - without the false positives.",
                "tagline": "Code review that actually catches bugs.",
                "value_props": [
                    {"pillar": "Accuracy", "description": "90% fewer false positives than SonarQube", "proof": "LLM context awareness"},
                    {"pillar": "Speed", "description": "PR reviewed in <2 minutes", "proof": "Parallel LLM analysis"},
                    {"pillar": "Actionable", "description": "Auto-fix suggestions, not just warnings", "proof": "One-click apply fixes"}
                ]
            },
            "channels": [
                {"channel": "GitHub Marketplace", "cac_estimate": 400, "conversion": 0.08, "priority": "high", "rationale": "High intent, native integration"},
                {"channel": "Content/SEO (dev blog)", "cac_estimate": 800, "conversion": 0.03, "priority": "high", "rationale": "Long-term compounding"},
                {"channel": "DevRel/Community", "cac_estimate": 1200, "conversion": 0.05, "priority": "medium", "rationale": "Trust building"},
                {"channel": "Partner integrations (CI/CD)", "cac_estimate": 900, "conversion": 0.04, "priority": "medium", "rationale": "Embedded workflow"}
            ],
            "launch": {
                "phases": [
                    {"name": "Private Beta", "duration_weeks": 6, "objectives": ["50 beta teams", "Feedback loop", "Stability"], "budget_pct": 20, "metrics": ["NPS>40", "<5% false positive", "99.9% uptime"]},
                    {"name": "Public Launch", "duration_weeks": 8, "objectives": ["GitHub Marketplace", "Content launch", "First 100 paying"], "budget_pct": 40, "metrics": ["100 paying", "CAC<$1200", "NPS>45"]},
                    {"name": "Scale", "duration_weeks": 12, "objectives": ["Enterprise motion", "Partner integrations", "International"], "budget_pct": 40, "metrics": ["$50k MRR", "3 channels", "Enterprise pipeline"]}
                ]
            },
            "metrics": {
                "leading": ["Weekly signups", "Trial activation rate", "Feature adoption", "NPS"],
                "lagging": ["MRR", "CAC", "LTV:CAC", "Churn", "NRR"],
                "board": ["MRR Growth", "CAC Payback", "LTV:CAC", "Burn Multiple"]
            },
            "budget": {
                "total": 180000,
                "by_phase": {"foundation": 36000, "launch": 72000, "scale": 72000},
                "by_channel": {"github_marketplace": 36000, "content_seo": 54000, "devrel": 36000, "partners": 54000}
            },
            "benchmarks": {
                "ltv_cac": 4.5,
                "payback_months": 8,
                "channel_diversity": 4
            }
        },
        "report": {
            "executive_summary": "CodeGuard achieves GO decision (81% confidence) with strong validation across all dimensions. TAM of $48B with 28% growth, validated pain score of 8/10 with 14 WTP signals, solution fit of 9/10 with clear differentiators, and unit economics exceeding benchmarks (LTV:CAC 4.5x, 8-month payback). Recommended: proceed with Series A raise to accelerate GTM.",
            "decision": "GO",
            "confidence": 0.81,
            "metrics": {
                "tam_usd": 48000000000,
                "sam_usd": 4800000000,
                "som_usd": 480000000,
                "pain_score": 8,
                "fit_score": 9,
                "viability_score": 8,
                "ltv_cac": 4.5,
                "payback_months": 8,
                "gross_margin": 0.78
            },
            "stages": {
                "market": {"score": 8.2, "summary": "$48B TAM growing 28% YoY. 6 direct competitors. Strong tailwinds from AI dev tools adoption.", "tam": 48000000000, "growth": 0.28},
                "pain": {"score": 8.0, "summary": "8/10 pain score with 14 WTP signals. Developers lose 30% time to review with low bug catch rate.", "wtp_signals": 14, "evidence_count": 23},
                "solution": {"score": 9.0, "summary": "9/10 fit. Clear mapping of features to validated pains. 3 strong differentiators vs SonarQube/CodeClimate.", "differentiators": 3, "risks": 3},
                "business": {"score": 8.0, "summary": "Strong unit economics: LTV:CAC 4.5x, 8mo payback, 78% margin. Exceeds all SaaS benchmarks.", "ltv_cac": 4.5, "payback": 8, "margin": 0.78},
                "gtm": {"score": 7.5, "summary": "4 channels with blended CAC $850. GitHub Marketplace primary. 8mo payback achievable.", "channels": 4, "ltv_cac": 4.5}
            },
            "decision_reasoning": "Weighted score 8.15/10. Strong across all dimensions. Only risk is GitHub competitive response, mitigated by deeper integration moat.",
            "risks": [
                {"risk": "GitHub launches competing feature", "severity": "high", "mitigation": "Deeper integration + unique data moat"},
                {"risk": "LLM cost increases", "severity": "medium", "mitigation": "Model optimization + caching"},
                {"risk": "Enterprise sales cycle longer than projected", "severity": "medium", "mitigation": "Bottom-up PLG motion"}
            ],
            "actions": {
                "immediate": ["Launch private beta with 50 teams", "Implement false positive reduction", "GitHub Marketplace listing"],
                "short_term": ["Content marketing launch", "DevRel hire", "Partner with CI/CD platforms"],
                "medium_term": ["Enterprise sales motion", "SOC2 compliance", "Multi-language support"]
            }
        }
    },
    "decision": {
        "decision": "GO",
        "confidence": 0.81,
        "scores": {
            "market": 8.2,
            "pain": 8.0,
            "solution": 9.0,
            "business": 8.0,
            "gtm": 7.5
        },
        "reasoning": "Weighted score 8.15/10. Strong across all dimensions. Only risk is GitHub competitive response, mitigated by deeper integration moat."
    },
    "stage_times": {
        "market": 3.2,
        "pain": 4.1,
        "solution": 2.8,
        "business": 3.5,
        "gtm": 2.9,
        "report": 1.8
    },
    "total_time_seconds": 18.4,
    "token_usage": {
        "total": 3400,
        "by_stage": {
            "market": 850,
            "pain": 720,
            "solution": 680,
            "business": 820,
            "gtm": 650,
            "report": 1200
        }
    }
}


if __name__ == "__main__":
    # Save mock results
    with open("test_results_detailed.json", "w") as f:
        json.dump(MOCK_RESULTS, f, indent=2)
    
    print("[OK] Mock test results saved to test_results_detailed.json")
    print(f"\nTest Idea: {TEST_IDEA}")
    print(f"\nDecision: {MOCK_RESULTS['decision']['decision']} ({MOCK_RESULTS['decision']['confidence']:.0%} confidence)")
    print("\nStage Scores:")
    for stage, score in MOCK_RESULTS['decision']['scores'].items():
        emoji = "[OK]" if score >= 7 else "[WARN]" if score >= 5 else "[FAIL]"
        print(f"  {emoji} {stage.title()}: {score:.1f}/10")
    print(f"\nTotal Time: {MOCK_RESULTS['total_time_seconds']}s")
    print(f"Total Tokens: {MOCK_RESULTS['token_usage']['total']}")
    print("\nKey Metrics:")
    m = MOCK_RESULTS['results']
    print(f"  TAM: ${m['market']['tam_usd']:,.0f}")
    print(f"  Pain Score: {m['pain']['pain_score']}/10")
    print(f"  Fit Score: {m['solution']['fit_score']}/10")
    print(f"  LTV:CAC: {m['business']['unit_economics']['ltv_cac_ratio']:.1f}x")
    print(f"  Payback: {m['business']['unit_economics']['payback_months']} months")
    print(f"  Gross Margin: {m['business']['unit_economics']['gross_margin']:.0%}")
    print(f"\nDecision: {MOCK_RESULTS['decision']['decision']} ({MOCK_RESULTS['decision']['confidence']:.0%})")
    print(f"Reasoning: {MOCK_RESULTS['decision']['reasoning']}")