#!/usr/bin/env python3
"""
Simple test to verify agent classes can be instantiated and have correct structure.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '.opencode'))

# Test that all agent modules can be imported and have correct structure
def test_imports():
    print("Testing imports...")
    
    from agents.market_research import MarketResearchAgent
    from agents.pain_point_validator import PainPointValidatorAgent
    from agents.solution_fit_analyzer import SolutionFitAnalyzerAgent
    from agents.business_model_validator import BusinessModelValidatorAgent
    from agents.gtm_strategist import GTMStrategistAgent
    from agents.report_generator import ReportGeneratorAgent
    from agents.supervisor import SupervisorAgent
    
    print("  All agent classes imported successfully")
    return True


def test_agent_structure():
    print("\nTesting agent structure...")
    
    from agents.market_research import MarketResearchAgent
    from agents.pain_point_validator import PainPointValidatorAgent
    from agents.solution_fit_analyzer import SolutionFitAnalyzerAgent
    from agents.business_model_validator import BusinessModelValidatorAgent
    from agents.gtm_strategist import GTMStrategistAgent
    from agents.report_generator import ReportGeneratorAgent
    from agents.supervisor import SupervisorAgent
    
    agents = [
        ("MarketResearchAgent", MarketResearchAgent),
        ("PainPointValidatorAgent", PainPointValidatorAgent),
        ("SolutionFitAnalyzerAgent", SolutionFitAnalyzerAgent),
        ("BusinessModelValidatorAgent", BusinessModelValidatorAgent),
        ("GTMStrategistAgent", GTMStrategistAgent),
        ("ReportGeneratorAgent", ReportGeneratorAgent),
        ("SupervisorAgent", SupervisorAgent),
    ]
    
    for name, agent_class in agents:
        # Check class attributes
        assert hasattr(agent_class, 'name'), f"{name} missing 'name' attribute"
        assert hasattr(agent_class, 'description'), f"{name} missing 'description' attribute"
        assert hasattr(agent_class, 'TOKEN_BUDGET'), f"{name} missing 'TOKEN_BUDGET' attribute"
        assert hasattr(agent_class, 'SYSTEM_PROMPT'), f"{name} missing 'SYSTEM_PROMPT' attribute"
        print(f"  ✓ {name}: name={agent_class.name}, budget={agent_class.TOKEN_BUDGET}")
    
    return True


def test_skills():
    print("\nTesting skills...")
    
    from skills.market_research import MarketResearchSkill
    from skills.pain_point_validation import PainPointValidationSkill
    from skills.solution_fit import SolutionFitSkill
    from skills.business_model import BusinessModelSkill
    from skills.gtm_strategy import GTMStrategySkill
    from skills.report_generation import ReportGenerationSkill
    
    skills = [
        ("MarketResearchSkill", MarketResearchSkill),
        ("PainPointValidationSkill", PainPointValidationSkill),
        ("SolutionFitSkill", SolutionFitSkill),
        ("BusinessModelSkill", BusinessModelSkill),
        ("GTMStrategySkill", GTMStrategySkill),
        ("ReportGenerationSkill", ReportGenerationSkill),
    ]
    
    for name, skill_class in skills:
        assert hasattr(skill_class, 'name'), f"{name} missing 'name' attribute"
        assert hasattr(skill_class, 'description'), f"{name} missing 'description' attribute"
        print(f"  ✓ {skill_class.name}: {skill_class.description[:50]}...")
    
    return True


def test_commands():
    print("\nTesting commands...")
    
    from commands.idea_generate import IdeaGenerateCommand
    from commands.idea_validate import IdeaValidateCommand
    
    commands = [
        ("IdeaGenerateCommand", IdeaGenerateCommand),
        ("IdeaValidateCommand", IdeaValidateCommand),
    ]
    
    for name, cmd_class in commands:
        assert hasattr(cmd_class, 'name'), f"{name} missing 'name' attribute"
        assert hasattr(cmd_class, 'description'), f"{name} missing 'description' attribute"
        assert hasattr(cmd_class, 'usage'), f"{name} missing 'usage' attribute"
        print(f"  ✓ {cmd_class.name}: {cmd_class.description[:50]}...")
    
    return True


def test_plugin_structure():
    print("\nTesting plugin structure...")
    
    from opencode import __init__ as opencode_init
    
    # Check plugin manifest exists
    import os
    plugin_json = os.path.join(os.path.dirname(__file__), '.opencode', 'opencode-plugin.json')
    assert os.path.exists(plugin_json), "opencode-plugin.json missing"
    print("  ✓ opencode-plugin.json exists")
    
    # Check plugin manifest content
    import json
    with open(plugin_json, 'r') as f:
        manifest = json.load(f)
    assert 'name' in manifest
    assert 'version' in manifest
    assert 'commands' in manifest
    print(f"  ✓ Plugin manifest valid: {manifest['name']} v{manifest['version']}")
    print(f"  Commands: {manifest['commands']}")
    
    return True


def main():
    print("="*60)
    print("STARTUP VALIDATOR - STRUCTURE VERIFICATION")
    print("="*60)
    
    tests = [
        ("Imports", test_imports),
        ("Agent Structure", test_agent_structure),
        ("Skills", test_skills),
        ("Commands", test_commands),
        ("Plugin Structure", test_plugin_structure),
    ]
    
    results = {}
    for name, test_func in tests:
        try:
            result = test_func()
            results[name] = result
            print(f"  {name}: {'PASS' if result else 'FAIL'}")
        except Exception as e:
            results[name] = False
            print(f"  {name}: FAIL - {e}")
    
    all_passed = all(results.values())
    print("\n" + "="*60)
    print(f"OVERALL: {'ALL TESTS PASSED' if all_passed else 'SOME TESTS FAILED'}")
    print("="*60)
    
    return all_passed


if __name__ == "__main__":
    import os
    success = main()
    exit(0 if success else 1)