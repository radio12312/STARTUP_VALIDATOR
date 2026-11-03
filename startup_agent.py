#!/usr/bin/env python3
"""
Startup Agent System - CLI with Slash Command Support

A multi-agent AI system for startup validation with:
- Market Research, Pain Point Validation, Solution Fit Analysis
- Business Model Validation, GTM Strategy, Report Generation
- Multi-provider LLM routing (Ollama, Groq, Together, OpenRouter)
- A2A protocol for agent communication
- MCP servers for tools (web search, calculator, file ops, vector DB)
- Comprehensive audit pipeline

Usage:
    startup-agent validate "Your startup idea" --depth mvp
    startup-agent serve --port 8000
    startup-agent session list
    startup-agent report <session_id>
"""

import asyncio
import argparse
import sys
import os
import json
from datetime import datetime
from typing import Optional, List

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.loader import load_config, Settings
from state.manager import StateManager
from models.router import ModelRouter
from models.schemas import ProviderName
from audit.manager import AuditManager
from tools.mcp_client import AgentMCPClient, DEFAULT_SERVERS
from a2a.client import MultiAgentClient
from agents import (
    create_agent,
    AgentType,
    ValidationDepth,
    create_supervisor_agent,
)
from agents.supervisor import MVPValidationResult


def setup_logging(level: str = "INFO") -> None:
    """Setup logging configuration."""
    import logging
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


async def run_validation(
    idea: str,
    depth: ValidationDepth = ValidationDepth.MVP,
    focus_areas: Optional[List[str]] = None,
    session_name: Optional[str] = None,
    config_path: Optional[str] = None,
) -> MVPValidationResult:
    """Run MVP validation for a startup idea."""
    
    # Load configuration
    settings = load_config(config_path) if config_path else load_config()
    
    # Initialize core components
    state_manager = StateManager(config=settings.state.model_dump())
    model_router = ModelRouter(
        provider_configs=settings.providers,
        router_config=settings.router
    )
    audit_manager = AuditManager(
        state_manager=state_manager,
        model_router=model_router,
        config=settings.model_dump().get("audit", {})
    )
    
    # Initialize MCP client
    mcp_client = AgentMCPClient(servers=DEFAULT_SERVERS)
    
    # Initialize multi-agent client
    multi_agent_client = MultiAgentClient()
    
    try:
        # Create session
        session_name = session_name or f"validation_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        session = state_manager.create_session(
            name=session_name,
            description=f"MVP Validation: {idea}",
            tags=["validation", depth.value],
            metadata={"idea": idea, "depth": depth.value}
        )
        
        print(f"📋 Created session: {session.session_id}")
        print(f"💡 Idea: {idea}")
        print(f"🔍 Depth: {depth.value}")
        print(f"🎯 Focus areas: {focus_areas or 'none'}")
        print("-" * 60)
        
        # Create supervisor agent
        supervisor = create_supervisor_agent(
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client,
            multi_agent_client=multi_agent_client
        )
        
        # Run validation
        from agents.base import AgentContext
        context = AgentContext(
            session_id=session.session_id,
            agent_id="supervisor",
            input_data={
                "idea": idea,
                "depth": depth.value,
                "focus_areas": focus_areas or []
            }
        )
        
        result = await supervisor.run(context)
        
        # Extract validation result
        validation_result = result.get("validation_result")
        
        if validation_result:
            print("\n" + "=" * 60)
            print("✅ VALIDATION COMPLETE")
            print("=" * 60)
            print(f"Decision: {validation_result.decision}")
            print(f"Confidence: {validation_result.confidence:.1%}")
            print(f"Stages completed: {result.get('stages_completed', 0)}")
            print(f"Stages failed: {result.get('stages_failed', 0)}")
            
            if validation_result.market_research:
                mr = validation_result.market_research
                print(f"\n📊 Market Research:")
                print(f"  TAM: ${mr.get('tam_usd', 0):,.0f}")
                print(f"  SAM: ${mr.get('sam_usd', 0):,.0f}")
                print(f"  SOM: ${mr.get('som_usd', 0):,.0f}")
                print(f"  Growth: {mr.get('market_growth_rate', 0):.1%}")
            
            if validation_result.pain_point_validation:
                pv = validation_result.pain_point_validation
                print(f"\n🎯 Pain Point Validation:")
                print(f"  Pain Score: {pv.get('pain_score', 0):.1f}/10")
                print(f"  WTP Signals: {pv.get('wtp_signals', 0)}")
                print(f"  Evidence Count: {pv.get('evidence_count', 0)}")
            
            if validation_result.audit_summary:
                audit = validation_result.audit_summary
                print(f"\n🔍 Audit Summary:")
                print(f"  Stages Audited: {audit.get('total_stages_audited', 0)}")
                print(f"  Passed: {audit.get('passed_audits', 0)}")
                print(f"  Avg Score: {audit.get('average_score', 0):.2f}")
            
            if validation_result.token_usage:
                tu = validation_result.token_usage
                print(f"\n💰 Token Usage:")
                print(f"  Total Tokens: {tu.get('total_tokens', 0):,}")
                print(f"  Total Cost: ${tu.get('total_cost_usd', 0):.4f}")
            
            print(f"\n📁 Artifacts saved to session: {session.session_id}")
            print(f"  - validation_plan.json")
            print(f"  - mvp_validation_result.json")
            print(f"  - decision_summary.md")
            print(f"  - stage_*.json")
        
        return validation_result
        
    finally:
        # Cleanup
        await mcp_client.close()
        await multi_agent_client.close_all()
        state_manager.close()


async def run_serve(
    host: str = "localhost",
    port: int = 8000,
    config_path: Optional[str] = None,
) -> None:
    """Run the A2A supervisor server."""
    from a2a.supervisor_server import create_supervisor_server
    
    config = load_config(config_path) if config_path else load_config()

    state_manager = StateManager(config=config.state.model_dump())
    model_router = ModelRouter(
        provider_configs=config.providers,
        router_config=config.router
    )
    audit_manager = AuditManager(
        state_manager=state_manager,
        model_router=model_router,
        config=config.model_dump().get("audit", {})
    )
    mcp_client = AgentMCPClient(servers=DEFAULT_SERVERS)
    
    server = create_supervisor_server(
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client,
        host=host,
        port=port
    )
    
    print(f"🚀 Starting A2A Supervisor Server on {host}:{port}")
    await server.start()


async def list_sessions(config_path: Optional[str] = None) -> None:
    """List all validation sessions."""
    config = load_config(config_path) if config_path else load_config()
    state_manager = StateManager(config=config.state.model_dump())
    
    sessions = state_manager.list_sessions()
    
    if not sessions:
        print("No sessions found.")
        return
    
    print(f"{'Session ID':<36} {'Name':<40} {'Status':<12} {'Created':<20} {'Idea'}")
    print("-" * 120)
    
    for s in sessions:
        idea = s.metadata.get("idea", "N/A")[:50]
        print(f"{s.session_id:<36} {s.name:<40} {s.status.value:<12} {s.created_at.strftime('%Y-%m-%d %H:%M'):<20} {idea}")
    
    state_manager.close()


async def show_session(session_id: str, config_path: Optional[str] = None) -> None:
    """Show detailed session information."""
    config = load_config(config_path) if config_path else load_config()
    state_manager = StateManager(config=config.state.model_dump())
    
    session = state_manager.get_session(session_id)
    if not session:
        print(f"Session not found: {session_id}")
        return
    
    print(f"Session: {session.name}")
    print(f"ID: {session.session_id}")
    print(f"Status: {session.status.value}")
    print(f"Created: {session.created_at}")
    print(f"Completed: {session.completed_at or 'N/A'}")
    print(f"Agents: {session.agent_count}")
    print(f"Tasks: {session.task_count}")
    print(f"Total Tokens: {session.total_tokens:,}")
    print(f"Total Cost: ${session.total_cost_usd:.4f}")
    print(f"Tags: {', '.join(session.tags)}")
    print(f"Metadata: {json.dumps(session.metadata, indent=2)}")
    
    # Show agents
    agents = state_manager.list_agents(session_id)
    if agents:
        print(f"\nAgents ({len(agents)}):")
        for a in agents:
            print(f"  - {a.name} ({a.role.value}) - {a.status} - {a.tokens_used} tokens")
    
    # Show validations
    validations = state_manager.list_validations(session_id)
    if validations:
        print(f"\nValidations ({len(validations)}):")
        for v in validations:
            print(f"  - {v.name} ({v.validator}) - {v.status.value} - Score: {v.score or 'N/A'}")
    
    # Show artifacts
    artifacts = state_manager.list_artifacts(session_id)
    if artifacts:
        print(f"\nArtifacts ({len(artifacts)}):")
        for a in artifacts:
            print(f"  - {a['name']} ({a['size']} bytes)")
    
    state_manager.close()


async def generate_report(session_id: str, config_path: Optional[str] = None) -> None:
    """Generate reliability report for a session."""
    config = load_config(config_path) if config_path else load_config()
    state_manager = StateManager(config=config.state.model_dump())
    
    report = state_manager.generate_reliability_report(session_id)
    
    print(f"📊 Reliability Report for Session: {session_id}")
    print("=" * 60)
    print(f"Overall Score: {report.overall_reliability_score:.2f}")
    print(f"Validations: {report.passed_validations}/{report.total_validations} passed")
    print(f"Cross-Validations: {report.consistent_cross_validations}/{report.total_cross_validations} consistent")
    print(f"\nAgent Reliability:")
    for agent, score in report.agent_reliability.items():
        print(f"  {agent}: {score:.1%}")
    print(f"\nRecommendations:")
    for rec in report.recommendations:
        print(f"  - {rec}")
    
    state_manager.close()


def main():
    """Main CLI entry point with slash command support."""
    parser = argparse.ArgumentParser(
        description="Startup Agent System - MVP Validation Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  startup-agent validate "AI code review for solo developers" --depth mvp
  startup-agent validate "My idea" --depth standard --focus market pain
  startup-agent serve --port 8000
  startup-agent session list
  startup-agent session show <session_id>
  startup-agent report <session_id>
        """
    )
    
    parser.add_argument(
        "--config",
        type=str,
        help="Path to configuration file"
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Validate command
    validate_parser = subparsers.add_parser("validate", help="Run MVP validation")
    validate_parser.add_argument("idea", type=str, help="Startup idea to validate")
    validate_parser.add_argument(
        "--depth",
        type=str,
        default="mvp",
        choices=["mvp", "standard", "thorough"],
        help="Validation depth"
    )
    validate_parser.add_argument(
        "--focus",
        type=str,
        nargs="+",
        default=[],
        help="Focus areas (e.g., market pain competitor)"
    )
    validate_parser.add_argument(
        "--session-name",
        type=str,
        help="Custom session name"
    )
    
    # Serve command
    serve_parser = subparsers.add_parser("serve", help="Run A2A supervisor server")
    serve_parser.add_argument("--host", type=str, default="localhost", help="Host to bind")
    serve_parser.add_argument("--port", type=int, default=8000, help="Port to bind")
    
    # Session commands
    session_parser = subparsers.add_parser("session", help="Session management")
    session_subparsers = session_parser.add_subparsers(dest="session_command")
    
    session_subparsers.add_parser("list", help="List all sessions")
    
    show_parser = session_subparsers.add_parser("show", help="Show session details")
    show_parser.add_argument("session_id", type=str, help="Session ID")
    
    # Report command
    report_parser = subparsers.add_parser("report", help="Generate reliability report")
    report_parser.add_argument("session_id", type=str, help="Session ID")
    
    # Config command
    config_parser = subparsers.add_parser("config", help="Configuration management")
    config_subparsers = config_parser.add_subparsers(dest="config_command")
    config_subparsers.add_parser("show", help="Show current configuration")
    config_subparsers.add_parser("validate", help="Validate configuration")
    
    # Init command
    init_parser = subparsers.add_parser("init", help="Initialize project with example config")
    init_parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    setup_logging(args.log_level)
    
    try:
        if args.command == "validate":
            depth = ValidationDepth(args.depth.lower())
            asyncio.run(run_validation(
                idea=args.idea,
                depth=depth,
                focus_areas=args.focus,
                session_name=args.session_name,
                config_path=args.config
            ))
            
        elif args.command == "serve":
            asyncio.run(run_serve(
                host=args.host,
                port=args.port,
                config_path=args.config
            ))
            
        elif args.command == "session":
            if args.session_command == "list":
                asyncio.run(list_sessions(config_path=args.config))
            elif args.session_command == "show":
                asyncio.run(show_session(args.session_id, config_path=args.config))
            else:
                session_parser.print_help()
                return 1
                
        elif args.command == "report":
            asyncio.run(generate_report(args.session_id, config_path=args.config))
            
        elif args.command == "config":
            if args.config_command == "show":
                config = load_config(args.config) if args.config else load_config()
                print(json.dumps(config.model_dump(), indent=2, default=str))
            elif args.config_command == "validate":
                try:
                    load_config(args.config) if args.config else load_config()
                    print("✅ Configuration is valid")
                except Exception as e:
                    print(f"❌ Configuration invalid: {e}")
                    return 1
            else:
                config_parser.print_help()
                return 1
                
        elif args.command == "init":
            init_project(args.force)
            
        else:
            parser.print_help()
            return 1
            
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] Interrupted by user")
        return 130
    except Exception as e:
        print(f"[ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


def init_project(force: bool = False) -> None:
    """Initialize project with example configuration."""
    import shutil
    
    files_to_create = {
        ".env.example": """# Startup Agent System - Environment Configuration
# Copy this file to .env and fill in your API keys

# LLM Provider API Keys
GROQ_API_KEY=
TOGETHER_API_KEY=
OPENROUTER_API_KEY=

# Local Ollama Configuration
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=llama3.1:8b

# Search API Keys (for web search MCP server)
SERPAPI_KEY=

# Optional Configuration Overrides
# CONFIG_PATH=config/settings.yaml
# DEFAULT_TEMPERATURE=0.7
# REQUEST_TIMEOUT=60
# MAX_RETRIES=3

# Logging
LOG_LEVEL=INFO
""",
        "config/settings.yaml": """# Model Provider Configuration
providers:
  local:
    enabled: true
    host: "http://localhost:11434"
    model: "llama3.1:8b"
    timeout: 60
    max_context: 4096
    temperature: 0.7

  groq:
    enabled: true
    model: "llama-3.1-70b-versatile"
    timeout: 60
    max_context: 32768
    temperature: 0.7

  together:
    enabled: true
    model: "meta-llama/Llama-3.1-405B-Instruct-Turbo"
    timeout: 120
    max_context: 131072
    temperature: 0.7

  openrouter:
    enabled: true
    model: "auto"
    timeout: 120
    max_context: 128000
    temperature: 0.7

# Router Configuration
router:
  fallback_chain: ["local", "groq", "together", "openrouter"]
  routing_rules:
    simple_task:
      max_context: 4096
      provider: "local"
      model: "llama3.1:8b"
    reasoning_task:
      provider: "groq"
      model: "llama-3.1-70b-versatile"
    complex_task:
      min_context: 32768
      provider: "together"
      model: "meta-llama/Llama-3.1-405B-Instruct-Turbo"
    fallback:
      provider: "openrouter"
      model: "auto"

# Retry Configuration
retry:
  max_attempts: 3
  min_wait: 1
  max_wait: 10
  exponential_base: 2

# Token Tracking
token_tracking:
  enabled: true
  log_file: "logs/token_usage.log"
  log_format: "json"

# Logging
logging:
  level: "INFO"
  format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
  file: "logs/agent_system.log"

# A2A Protocol Configuration
a2a:
  host: "localhost"
  port_range: [8000, 8100]
  supervisor_port: 8000
  transport: "http"
  timeout_seconds: 300

# MCP Server Configuration
mcp:
  servers:
    web_search:
      enabled: true
      port: 8101
      timeout: 60
    calculator:
      enabled: true
      port: 8102
      timeout: 60
    file_ops:
      enabled: true
      port: 8103
      timeout: 120
    vector_db:
      enabled: true
      port: 8104
      timeout: 60

# State Management Configuration
state:
  file_based:
    enabled: true
    base_path: "./workspace"
    format: "markdown"
  sqlite:
    enabled: true
    path: "./workspace/state.db"
  vector_db:
    enabled: true
    type: "chroma"
    path: "./workspace/chroma_db"
    embedding_model: "all-MiniLM-L6-v2"
"""
    }
    
    for filepath, content in files_to_create.items():
        if os.path.exists(filepath) and not force:
            print(f"[WARNING] {filepath} already exists (use --force to overwrite)")
            continue
        
        dir_path = os.path.dirname(filepath)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        with open(filepath, "w") as f:
            f.write(content)
        print(f"[OK] Created {filepath}")
    
    # Create workspace directories
    dirs = ["workspace", "logs", "workspace/chroma_db"]
    for d in dirs:
        os.makedirs(d, exist_ok=True)
        print(f"[OK] Created directory: {d}")
    
    print("\n[SUCCESS] Project initialized!")
    print("\nNext steps:")
    print("  1. Copy .env.example to .env and add your API keys:")
    print("     cp .env.example .env")
    print("  2. Install dependencies:")
    print("     pip install -e \".[dev]\"")
    print("  3. Start Ollama (for local provider):")
    print("     ollama serve && ollama pull llama3.1:8b")
    print("  4. Run your first validation:")
    print("     startup-agent validate \"Your startup idea\" --depth mvp")


if __name__ == "__main__":
    sys.exit(main())