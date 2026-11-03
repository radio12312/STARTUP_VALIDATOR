#!/usr/bin/env python3
"""
Standalone MVP Validation Script

Runs validation using local agent instances directly (no A2A servers needed).
Usage: python standalone_validate.py "your startup idea" [--depth mvp|standard|thorough]
"""

import asyncio
import argparse
import sys
import os
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config.loader import load_config, Settings
from state.manager import StateManager
from models.router import ModelRouter
from models.schemas import ProviderName
from audit.manager import AuditManager
from tools.mcp_client import AgentMCPClient, DEFAULT_SERVERS
from agents.supervisor import (
    SupervisorAgent, 
    ValidationDepth, 
    MVPValidationResult,
    create_supervisor_agent
)
from agents.research.market_research import create_market_research_agent
from agents.research.pain_point_validator import create_pain_point_validator_agent
from agents.base import AgentContext


class LocalSupervisorAgent(SupervisorAgent):
    """Supervisor that runs agents locally instead of via A2A."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Initialize local agents
        self._local_agents = {}
    
    def _get_local_agent(self, agent_type: str):
        """Get or create a local agent instance."""
        if agent_type not in self._local_agents:
            if agent_type == "market_research":
                self._local_agents[agent_type] = create_market_research_agent(
                    state_manager=self.state_manager,
                    model_router=self.model_router,
                    audit_manager=self.audit_manager,
                    mcp_client=self.mcp_client
                )
            elif agent_type == "pain_point_validator":
                self._local_agents[agent_type] = create_pain_point_validator_agent(
                    state_manager=self.state_manager,
                    model_router=self.model_router,
                    audit_manager=self.audit_manager,
                    mcp_client=self.mcp_client
                )
            # Add more agents as needed for standard/thorough depth
            else:
                raise ValueError(f"Unknown agent type: {agent_type}")
        return self._local_agents[agent_type]
    
    async def _run_agent_stage(self, agent_type: str, input_data: Dict[str, Any], stage_config: Dict[str, Any]) -> Dict[str, Any]:
        """Run a single agent stage locally (instead of via A2A)."""
        agent = self._get_local_agent(agent_type)
        
        context = AgentContext(
            session_id=input_data["parent_session_id"],
            agent_id=agent_type,
            input_data={
                "idea": input_data["idea"],
                "depth": input_data["depth"],
                "focus_areas": input_data["focus_areas"]
            }
        )
        
        try:
            result = await agent.run(context)
            return {"output": result.get("output", {})}
        except Exception as e:
            return {"error": str(e), "status": "failed"}


async def run_validation(
    idea: str,
    depth: ValidationDepth = ValidationDepth.MVP,
    focus_areas: list = None,
    config_path: str = None,
) -> MVPValidationResult:
    """Run MVP validation locally."""
    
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
    mcp_client = AgentMCPClient(servers=DEFAULT_SERVERS)
    
    try:
        # Create session
        session_name = f"validation_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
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
        
        # Create local supervisor agent
        supervisor = LocalSupervisorAgent(
            config=__import__('agents.base', fromlist=['AgentConfig']).AgentConfig(
                role=__import__('state.schemas', fromlist=['AgentRole']).AgentRole.ORCHESTRATOR,
                name="supervisor",
                system_prompt="""You are the Supervisor Agent for a startup validation system.
Your role is to orchestrate the validation of startup ideas by coordinating
specialized research agents and making Go/No-Go decisions based on evidence.""",
                task_type=__import__('models.router', fromlist=['TaskType']).TaskType.COMPLEX,
                temperature=0.5,
            ),
            state_manager=state_manager,
            model_router=model_router,
            audit_manager=audit_manager,
            mcp_client=mcp_client,
            multi_agent_client=None  # Not needed for local mode
        )
        
        # Run validation using supervisor's execute method
        context = AgentContext(
            session_id=session.session_id,
            agent_id="supervisor",
            input_data={
                "idea": idea,
                "depth": depth.value,
                "focus_areas": focus_areas or []
            }
        )
        
        result = await supervisor.execute(context)
        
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
        
        return validation_result
        
    finally:
        # Cleanup
        await mcp_client.close()
        state_manager.close()


def main():
    parser = argparse.ArgumentParser(description="Standalone MVP Validation")
    parser.add_argument("idea", type=str, help="Startup idea to validate")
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
        help="Focus areas (e.g., market pain competitor)"
    )
    parser.add_argument("--config", type=str, help="Path to configuration file")
    
    args = parser.parse_args()
    
    depth = ValidationDepth(args.depth.lower())
    
    try:
        asyncio.run(run_validation(
            idea=args.idea,
            depth=depth,
            focus_areas=args.focus,
            config_path=args.config
        ))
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