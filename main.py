#!/usr/bin/env python3
"""Main CLI entry point for the Startup Agent System.

Usage:
    python main.py validate "AI code review for solo developers" --depth mvp
    python main.py validate "My startup idea" --depth standard --focus market pain
    python main.py serve --port 8000
    python main.py session list
    python main.py session show <session_id>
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
        handlers=[
            logging.StreamHandler(sys.stdout),
        ]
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
        
        print(f"Created session: {session.session_id}")
        print(f"Idea: {idea}")
        print(f"Depth: {depth.value}")
        print(f"Focus areas: {focus_areas or 'none'}")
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
            print("VALIDATION COMPLETE")
            print("=" * 60)
            print(f"Decision: {validation_result.decision}")
            print(f"Confidence: {validation_result.confidence:.1%}")
            print(f"Stages completed: {result.get('stages_completed', 0)}")
            print(f"Stages failed: {result.get('stages_failed', 0)}")
            
            if validation_result.market_research:
                mr = validation_result.market_research
                print(f"\nMarket Research:")
                print(f"  TAM: ${mr.get('tam_usd', 0):,.0f}")
                print(f"  SAM: ${mr.get('sam_usd', 0):,.0f}")
                print(f"  SOM: ${mr.get('som_usd', 0):,.0f}")
                print(f"  Growth: {mr.get('market_growth_rate', 0):.1%}")
            
            if validation_result.pain_point_validation:
                pv = validation_result.pain_point_validation
                print(f"\nPain Point Validation:")
                print(f"  Pain Score: {pv.get('pain_score', 0):.1f}/10")
                print(f"  WTP Signals: {pv.get('wtp_signals', 0)}")
                print(f"  Evidence Count: {pv.get('evidence_count', 0)}")
            
            if validation_result.audit_summary:
                audit = validation_result.audit_summary
                print(f"\nAudit Summary:")
                print(f"  Stages Audited: {audit.get('total_stages_audited', 0)}")
                print(f"  Passed: {audit.get('passed_audits', 0)}")
                print(f"  Avg Score: {audit.get('average_score', 0):.2f}")
            
            if validation_result.token_usage:
                tu = validation_result.token_usage
                print(f"\nToken Usage:")
                print(f"  Total Tokens: {tu.get('total_tokens', 0):,}")
                print(f"  Total Cost: ${tu.get('total_cost_usd', 0):.4f}")
            
            print(f"\nArtifacts saved to session: {session.session_id}")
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
    
    print(f"Starting A2A Supervisor Server on {host}:{port}")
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
    
    print(f"Reliability Report for Session: {session_id}")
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
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Startup Agent System - MVP Validation Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py validate "AI code review for solo developers" --depth mvp
  python main.py validate "My idea" --depth standard --focus market pain
  python main.py serve --port 8000
  python main.py session list
  python main.py session show <session_id>
  python main.py report <session_id>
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
            
        else:
            parser.print_help()
            return 1
            
    except KeyboardInterrupt:
        print("\nInterrupted by user")
        return 130
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())