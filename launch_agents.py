#!/usr/bin/env python3
"""
Launch script to start all A2A agent servers for the Startup Agent System.

Run this before using the validation commands.
"""

import asyncio
import sys
import os
import signal
import subprocess
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

# Server configurations
SERVERS = [
    {"name": "supervisor", "port": 8000, "module": "a2a.supervisor_server", "function": "run_supervisor"},
    {"name": "market_research", "port": 8001, "module": "agents.research.market_research_server", "function": "run_market_research_server"},
    {"name": "pain_point_validator", "port": 8002, "module": "agents.research.pain_point_validator_server", "function": "run_pain_point_validator_server"},
    {"name": "solution_fit_analyzer", "port": 8003, "module": "agents.research.solution_fit_analyzer_server", "function": "run_solution_fit_analyzer_server"},
    {"name": "business_model_validator", "port": 8004, "module": "agents.research.business_model_validator_server", "function": "run_business_model_validator_server"},
    {"name": "gtm_strategist", "port": 8005, "module": "agents.research.gtm_strategist_server", "function": "run_gtm_strategist_server"},
    {"name": "report_generator", "port": 8006, "module": "agents.research.report_generator_server", "function": "run_report_generator_server"},
]

# Since the individual agent servers don't exist yet, we'll use a generic approach
# Each agent needs a server that loads its agent card and task handler
GENERIC_SERVER_TEMPLATE = '''
import asyncio
import sys
sys.path.insert(0, r"{project_root}")

from a2a.agent_card import get_agent_card
from a2a.server import run_server
from agents.{agent_module} import create_{agent_name}_agent
from config.loader import load_config
from state.manager import StateManager
from models.router import ModelRouter
from models.schemas import ProviderName
from audit.manager import AuditManager
from tools.mcp_client import AgentMCPClient, DEFAULT_SERVERS

async def run_{agent_name}_server(host="localhost", port={port}, config_path=None):
    """Run the {agent_name} A2A server."""
    config = load_config(config_path) if config_path else load_config()
    
    # Create agent card
    agent_card = get_agent_card("{agent_name}", f"http://{host}", port)
    
    # Create agent instance
    state_manager = StateManager(config=config.get("state", {{}}))
    model_router = ModelRouter(
        provider_configs=config.get("providers", {{}}),
        router_config=config.get("router", {{}})
    )
    audit_manager = AuditManager(
        state_manager=state_manager,
        model_router=model_router,
        config=config.get("audit", {{}})
    )
    mcp_client = AgentMCPClient(servers=DEFAULT_SERVERS)
    
    agent = create_{agent_name}_agent(
        state_manager=state_manager,
        model_router=model_router,
        audit_manager=audit_manager,
        mcp_client=mcp_client,
    )
    
    # Task handler
    async def task_handler(task, message):
        from a2a.protocol import Message, MessagePart, PartType, MessageRole, create_text_part
        from agents.base import AgentContext
        
        # Extract input data
        input_data = {{}}
        for part in message.parts:
            if part.type == PartType.DATA and part.data:
                input_data = part.data
            elif part.type == PartType.TEXT and part.text:
                try:
                    import json
                    input_data = json.loads(part.text)
                except:
                    input_data = {{"idea": part.text}}
        
        context = AgentContext(
            session_id=task.contextId,
            agent_id="{agent_name}",
            input_data=input_data
        )
        
        try:
            result = await agent.run(context)
            output = result.get("output", {{}})
            
            # Create response artifact
            from a2a.protocol import create_json_artifact
            artifact = create_json_artifact(
                name="{agent_name}_result",
                data=output,
                description="{agent_name} results"
            )
            task.add_artifact(artifact)
            
            task.update_status(TaskState.COMPLETED, "Completed", 1.0)
        except Exception as e:
            task.update_status(TaskState.FAILED, f"Error: {{e}}", 0)
        
        yield task
    
    from a2a.protocol import TaskState
    
    await run_server(agent_card, host, port, task_handler)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default={port})
    parser.add_argument("--config", default=None)
    args = parser.parse_args()
    
    asyncio.run(run_{agent_name}_server(args.host, args.port, args.config))
'''

# Check if individual server files exist
async def check_servers():
    """Check which servers are running."""
    import aiohttp
    
    running = []
    for server in SERVERS:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"http://localhost:{server['port']}/health", timeout=aiohttp.ClientTimeout(total=2)) as resp:
                    if resp.status == 200:
                        running.append(server['name'])
        except:
            pass
    return running

async def start_servers():
    """Start all required servers."""
    processes = []
    
    for server in SERVERS:
        # Check if already running
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(f"http://localhost:{server['port']}/health", timeout=aiohttp.ClientTimeout(total=2)):
                    print(f"✓ {server['name']} already running on port {server['port']}")
                    continue
        except:
            pass
        
        # Start server
        print(f"Starting {server['name']} on port {server['port']}...")
        proc = subprocess.Popen([
            sys.executable, "-m", server['module']
        ], cwd=Path(__file__).parent)
        processes.append((server['name'], proc))
        await asyncio.sleep(1)  # Stagger startup
    
    # Wait for all to be ready
    print("Waiting for servers to be ready...")
    for _ in range(30):
        running = await check_servers()
        if len(running) == len(SERVERS):
            print(f"✓ All {len(SERVERS)} servers running!")
            return processes
        await asyncio.sleep(1)
    
    print("Warning: Not all servers started in time")
    return processes

async def stop_servers(processes):
    """Stop all server processes."""
    for name, proc in processes:
        print(f"Stopping {name}...")
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

async def main():
    """Main entry point."""
    import argparse
    parser = argparse.ArgumentParser(description="Launch A2A agent servers")
    parser.add_argument("action", choices=["start", "stop", "status"], help="Action to perform")
    args = parser.parse_args()
    
    if args.action == "status":
        running = await check_servers()
        print(f"Running servers: {running}")
        return
    
    if args.action == "stop":
        # Find and stop processes on our ports
        for server in SERVERS:
            try:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"http://localhost:{server['port']}/health"):
                        pass
            except:
                continue
        print("Stop functionality requires process tracking")
        return
    
    if args.action == "start":
        processes = await start_servers()
        print("\nAll servers started. Press Ctrl+C to stop.")
        try:
            # Keep running until interrupted
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            print("\nShutting down...")
            await stop_servers(processes)

if __name__ == "__main__":
    asyncio.run(main())