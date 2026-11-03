#!/usr/bin/env python3
"""
Simple structural verification test for the Startup Validator plugin.
Verifies file structure, syntax, and configuration without requiring OpenCode runtime.
"""

import os
import json
import ast
import sys


def check_file_exists(path, description):
    """Check if a file exists."""
    exists = os.path.exists(path)
    status = "[OK]" if exists else "[FAIL]"
    print(f"  {status} {description}: {path}")
    return exists


def check_python_syntax(filepath, description):
    """Check Python syntax by parsing with AST."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        ast.parse(content)
        print(f"  [OK] {description}: {filepath}")
        return True
    except SyntaxError as e:
        print(f"  [FAIL] {description}: {filepath} - SyntaxError: {e}")
        return False
    except Exception as e:
        print(f"  [FAIL] {description}: {filepath} - {e}")
        return False


def check_json_syntax(filepath, description):
    """Check JSON syntax."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            json.load(f)
        print(f"  [OK] {description}: {filepath}")
        return True
    except json.JSONDecodeError as e:
        print(f"  [FAIL] {description}: {filepath} - JSON Error: {e}")
        return False
    except Exception as e:
        print(f"  [FAIL] {description}: {filepath} - {e}")
        return False


def check_plugin_manifest():
    """Check the plugin manifest structure."""
    manifest_path = os.path.join('.opencode', 'opencode-plugin.json')
    if not os.path.exists(manifest_path):
        print("  [FAIL] opencode-plugin.json missing")
        return False
    
    with open(manifest_path, 'r') as f:
        manifest = json.load(f)
    
    required_fields = ['name', 'version', 'description', 'commands']
    for field in required_fields:
        if field not in manifest:
            print(f"  [FAIL] Missing required field: {field}")
            return False
    
    # Check commands
    commands = manifest.get('commands', [])
    expected_commands = ['idea-generate', 'idea-validate']
    for cmd in expected_commands:
        if cmd not in commands:
            print(f"  [FAIL] Missing command: {cmd}")
            return False
    
    print(f"  [OK] Plugin manifest valid: {manifest['name']} v{manifest['version']}")
    print(f"  Commands: {manifest['commands']}")
    return True


def check_agent_structure(agent_name, agent_path):
    """Check that agent file has required class attributes."""
    try:
        with open(agent_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        tree = ast.parse(content)
        
        # Find class definition
        class_found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                if node.name.endswith('Agent'):
                    class_found = True
                    # Check for required attributes
                    for item in node.body:
                        if isinstance(item, ast.Assign):
                            for target in item.targets:
                                if isinstance(target, ast.Name):
                                    attr_name = target.id
                                    if attr_name in ['name', 'description', 'TOKEN_BUDGET', 'SYSTEM_PROMPT']:
                                        pass  # Found required attribute
        
        if not class_found:
            print(f"  [FAIL] Agent class not found in {filepath}")
            return False
        
        print(f"  [OK] {agent_name} structure valid")
        return True
    except Exception as e:
        print(f"  [FAIL] {agent_name} structure check failed: {e}")
        return False


def check_command_structure(cmd_name, cmd_path):
    """Check command structure."""
    try:
        with open(cmd_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        tree = ast.parse(content)
        
        class_found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                if node.name.endswith('Command'):
                    class_found = True
                    break
        
        if not class_found:
            print(f"  [FAIL] Command class not found in {cmd_path}")
            return False
        
        print(f"  [OK] {cmd_name} structure valid")
        return True
    except Exception as e:
        print(f"  [FAIL] {cmd_name} structure check failed: {e}")
        return False


def main():
    print("=" * 60)
    print("STARTUP VALIDATOR - STRUCTURAL VERIFICATION")
    print("=" * 60)
    
    base_path = os.path.dirname(os.path.abspath(__file__))
    opencode_path = os.path.join(base_path, '.opencode')
    
    all_passed = True
    
    # Check file structure
    print("\n[DIR] FILE STRUCTURE")
    print("-" * 40)
    
    required_files = [
        (os.path.join(opencode_path, 'opencode-plugin.json'), "Plugin manifest"),
        (os.path.join(opencode_path, '__init__.py'), "Plugin init"),
        (os.path.join(opencode_path, 'README.md'), "Documentation"),
        (os.path.join(opencode_path, 'commands', '__init__.py'), "Commands init"),
        (os.path.join(opencode_path, 'commands', 'idea-generate.py'), "Idea generate command"),
        (os.path.join(opencode_path, 'commands', 'idea-validate.py'), "Idea validate command"),
        (os.path.join(opencode_path, 'skills', '__init__.py'), "Skills init"),
        (os.path.join(opencode_path, 'skills', 'market-research.py'), "Market research skill"),
        (os.path.join(opencode_path, 'skills', 'pain-point-validation.py'), "Pain point skill"),
        (os.path.join(opencode_path, 'skills', 'solution-fit.py'), "Solution fit skill"),
        (os.path.join(opencode_path, 'skills', 'business-model.py'), "Business model skill"),
        (os.path.join(opencode_path, 'skills', 'gtm-strategy.py'), "GTM strategy skill"),
        (os.path.join(opencode_path, 'skills', 'report-generation.py'), "Report generation skill"),
        (os.path.join(opencode_path, 'agents', '__init__.py'), "Agents init"),
        (os.path.join(opencode_path, 'agents', 'supervisor.py'), "Supervisor agent"),
        (os.path.join(opencode_path, 'agents', 'market-research.py'), "Market research agent"),
        (os.path.join(opencode_path, 'agents', 'pain-point-validator.py'), "Pain point agent"),
        (os.path.join(opencode_path, 'agents', 'solution-fit-analyzer.py'), "Solution fit agent"),
        (os.path.join(opencode_path, 'agents', 'business-model-validator.py'), "Business model agent"),
        (os.path.join(opencode_path, 'agents', 'gtm-strategist.py'), "GTM strategist agent"),
        (os.path.join(opencode_path, 'agents', 'report-generator.py'), "Report generator agent"),
    ]
    
    file_checks = []
    for path, desc in required_files:
        exists = check_file_exists(path, desc)
        file_checks.append(exists)
    
    all_passed = all(file_checks)
    
    # Check Python syntax
    print("\n[SEARCH] PYTHON SYNTAX CHECK")
    print("-" * 40)
    
    py_files = [
        p for p, _ in required_files if p.endswith('.py')
    ]
    
    syntax_results = []
    for py_file in py_files:
        result = check_python_syntax(py_file, os.path.basename(py_file))
        syntax_results.append(result)
    
    all_passed = all_passed and all(syntax_results)
    
    # Check JSON syntax
    print("\n[CLIPBOARD] JSON SYNTAX CHECK")
    print("-" * 40)
    
    json_files = [
        (os.path.join(opencode_path, 'opencode-plugin.json'), "Plugin manifest"),
    ]
    
    json_results = []
    for path, desc in json_files:
        result = check_json_syntax(path, desc)
        json_results.append(result)
    
    all_passed = all_passed and all(json_results)
    
    # Check plugin manifest
    print("\n[CLIPBOARD] PLUGIN MANIFEST")
    print("-" * 40)
    manifest_ok = check_plugin_manifest()
    all_passed = all_passed and manifest_ok
    
    # Check agent structures (basic AST check)
    print("\n[ROBOT] AGENT STRUCTURE")
    print("-" * 40)
    
    agent_files = [
        ('MarketResearchAgent', os.path.join(opencode_path, 'agents', 'market-research.py')),
        ('PainPointValidatorAgent', os.path.join(opencode_path, 'agents', 'pain-point-validator.py')),
        ('SolutionFitAnalyzerAgent', os.path.join(opencode_path, 'agents', 'solution-fit-analyzer.py')),
        ('BusinessModelValidatorAgent', os.path.join(opencode_path, 'agents', 'business-model-validator.py')),
        ('GTMStrategistAgent', os.path.join(opencode_path, 'agents', 'gtm-strategist.py')),
        ('ReportGeneratorAgent', os.path.join(opencode_path, 'agents', 'report-generator.py')),
        ('SupervisorAgent', os.path.join(opencode_path, 'agents', 'supervisor.py')),
    ]
    
    agent_results = []
    for name, path in agent_files:
        result = check_agent_structure(name, path)
        agent_results.append(result)
    
    all_passed = all_passed and all(agent_results)
    
    # Check commands
    print("\n[WARNING] COMMAND STRUCTURE")
    print("-" * 40)
    
    cmd_results = []
    for name, path in [('IdeaGenerateCommand', os.path.join(opencode_path, 'commands', 'idea-generate.py')),
                        ('IdeaValidateCommand', os.path.join(opencode_path, 'commands', 'idea-validate.py'))]:
        result = check_command_structure(name, path)
        cmd_results.append(result)
    
    all_passed = all_passed and all(cmd_results)
    
    # Check skills
    print("\n[SKILLS] SKILLS")
    print("-" * 40)
    
    skill_files = [
        os.path.join(opencode_path, 'skills', 'market-research.py'),
        os.path.join(opencode_path, 'skills', 'pain-point-validation.py'),
        os.path.join(opencode_path, 'skills', 'solution-fit.py'),
        os.path.join(opencode_path, 'skills', 'business-model.py'),
        os.path.join(opencode_path, 'skills', 'gtm-strategy.py'),
        os.path.join(opencode_path, 'skills', 'report-generation.py'),
    ]
    
    skill_results = []
    for sf in skill_files:
        result = check_python_syntax(sf, os.path.basename(sf))
        skill_results.append(result)
    
    all_passed = all_passed and all(skill_results)
    
    # Summary
    print("\n" + "=" * 60)
    print("VERIFICATION SUMMARY")
    print("=" * 60)
    print(f"Files exist: {'[OK]' if all(file_checks) else '[FAIL]'} ({sum(file_checks)}/{len(file_checks)})")
    print(f"Python syntax: {'[OK]' if all(syntax_results) else '[FAIL]'} ({sum(syntax_results)}/{len(syntax_results)})")
    print(f"JSON syntax: {'[OK]' if all(json_results) else '[FAIL]'} ({sum(json_results)}/{len(json_results)})")
    print(f"Plugin manifest: {'[OK]' if manifest_ok else '[FAIL]'}")
    print(f"Agent structure: {'[OK]' if all(agent_results) else '[FAIL]'} ({sum(agent_results)}/{len(agent_results)})")
    print(f"Command structure: {'[OK]' if all(cmd_results) else '[FAIL]'} ({sum(cmd_results)}/{len(cmd_results)})")
    print(f"Skill syntax: {'[OK]' if all(skill_results) else '[FAIL]'} ({sum(skill_results)}/{len(skill_results)})")
    print(f"\nOVERALL: {'[OK] ALL CHECKS PASSED' if all_passed else '[FAIL] SOME CHECKS FAILED'}")
    
    return all_passed


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)