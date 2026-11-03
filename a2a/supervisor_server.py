"""
Supervisor A2A Server

Main entry point for the supervisor A2A server that orchestrates the
multi-agent startup validation pipeline.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
from typing import Any, AsyncGenerator, Dict, List, Optional

import uvicorn
import yaml

from a2a.agent_card import create_supervisor_agent_card, get_all_agent_cards
from a2a.client import A2AClient, MultiAgentClient
from a2a.protocol import (
    AgentCard,
    Artifact,
    ArtifactPart,
    ArtifactType,
    Message,
    MessagePart,
    MessageRole,
    PartType,
    Task,
    TaskState,
    TaskStatus,
    create_data_part,
    create_text_part,
    create_user_message,
    create_text_artifact,
    create_json_artifact,
)
from a2a.server import A2AServer, create_a2a_app

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class SupervisorAgent:
    """
    Supervisor agent that orchestrates the multi-agent validation pipeline.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.a2a_config = config.get("a2a", {})
        self.host = self.a2a_config.get("host", "localhost")
        self.port = self.a2a_config.get("supervisor_port", 8000)
        self.port_range = self.a2a_config.get("port_range", [8000, 8100])
        self.timeout = self.a2a_config.get("timeout_seconds", 300)

        # Agent URLs
        self.base_url = f"http://{self.host}"
        self.agent_ports = {
            "market_research": 8001,
            "pain_point_validator": 8002,
            "solution_fit_analyzer": 8003,
            "business_model_validator": 8004,
            "gtm_strategist": 8005,
            "report_generator": 8006,
        }

        self.multi_client = MultiAgentClient(self.base_url, self.agent_ports, self.timeout)
        self._running_tasks: Dict[str, Task] = {}

    async def initialize(self) -> None:
        """Initialize connections to all agents."""
        logger.info("Initializing supervisor agent...")
        # Verify all agent cards are accessible
        for agent_type in self.agent_ports:
            try:
                card = await self.multi_client.get_agent_card(agent_type)
                logger.info(f"Connected to {card.name} at {card.url}")
            except Exception as e:
                logger.warning(f"Could not connect to {agent_type}: {e}")

    async def shutdown(self) -> None:
        """Shutdown all connections."""
        logger.info("Shutting down supervisor agent...")
        await self.multi_client.close_all()

    async def handle_validation_request(
        self,
        task: Task,
        message: Message,
    ) -> AsyncGenerator[Task, None]:
        """
        Handle a validation request by orchestrating the multi-agent pipeline.
        """
        # Extract request data from message
        request_data = {}
        for part in message.parts:
            if part.type == PartType.DATA and part.data:
                request_data = part.data
            elif part.type == PartType.TEXT and part.text:
                # Try to parse as JSON
                try:
                    import json
                    request_data = json.loads(part.text)
                except json.JSONDecodeError:
                    request_data = {"idea": part.text}

        idea = request_data.get("idea", "")
        depth = request_data.get("depth", "standard")
        focus_areas = request_data.get("focus_areas", [])

        if not idea:
            task.update_status(TaskState.FAILED, "No idea provided in request")
            yield task
            return

        logger.info(f"Starting validation for idea: {idea[:100]}...")

        # Update status - starting
        task.update_status(TaskState.WORKING, "Initializing validation pipeline...", 0.05)
        yield task

        # Collect results from all agents
        agent_results = {}

        # Define validation stages
        stages = [
            ("market_research", "Market Research", 0.15),
            ("pain_point_validator", "Pain Point Validation", 0.30),
            ("solution_fit_analyzer", "Solution Fit Analysis", 0.45),
            ("business_model_validator", "Business Model Validation", 0.60),
            ("gtm_strategist", "GTM Strategy", 0.75),
            ("report_generator", "Report Generation", 0.90),
        ]

        for i, (agent_type, stage_name, progress) in enumerate(stages):
            task.update_status(TaskState.WORKING, f"Running {stage_name}...", progress)
            yield task

            try:
                client = await self.multi_client.get_client(agent_type)

                # Prepare input for this agent
                agent_input = {
                    "idea": idea,
                    "depth": depth,
                    "focus_areas": focus_areas,
                    "previous_results": agent_results,
                }

                # Send to agent and wait for completion
                result = await client.send_data(agent_input)

                # Get full task with artifacts
                full_task = await client.get_task(result.id)
                agent_results[agent_type] = {
                    "task_id": result.id,
                    "status": full_task.status.state.value,
                    "artifacts": [a.model_dump() for a in full_task.artifacts],
                    "messages": [m.model_dump() for m in full_task.messages],
                }

                logger.info(f"{stage_name} completed: {full_task.status.state.value}")

                # Add progress artifact
                progress_artifact = create_json_artifact(
                    name=f"{agent_type}_result",
                    data=agent_results[agent_type],
                    description=f"{stage_name} results"
                )
                task.add_artifact(progress_artifact)

            except Exception as e:
                logger.error(f"{stage_name} failed: {e}")
                agent_results[agent_type] = {
                    "error": str(e),
                    "status": "failed"
                }

                error_artifact = create_text_artifact(
                    name=f"{agent_type}_error",
                    text=f"{stage_name} failed: {e}",
                    description=f"{stage_name} error"
                )
                task.add_artifact(error_artifact)

            task.update_status(TaskState.WORKING, f"{stage_name} completed", progress + 0.02)
            yield task

        # Generate final report
        task.update_status(TaskState.WORKING, "Generating final report...", 0.95)
        yield task

        # Create comprehensive final report
        final_report = self._generate_final_report(idea, depth, agent_results)

        report_artifact = create_text_artifact(
            name="validation_report",
            text=final_report,
            description="Complete startup validation report"
        )
        task.add_artifact(report_artifact)

        # Also create JSON summary
        summary_artifact = create_json_artifact(
            name="validation_summary",
            data={
                "idea": idea,
                "depth": depth,
                "focus_areas": focus_areas,
                "agent_results": agent_results,
                "timestamp": task.updatedAt.isoformat(),
            },
            description="Structured validation summary"
        )
        task.add_artifact(summary_artifact)

        # Complete
        task.update_status(TaskState.COMPLETED, "Validation pipeline completed", 1.0)
        yield task

    def _generate_final_report(
        self,
        idea: str,
        depth: str,
        agent_results: Dict[str, Any]
    ) -> str:
        """Generate a comprehensive final report from all agent results."""
        lines = [
            "# Startup Idea Validation Report",
            "",
            f"**Idea:** {idea}",
            f"**Validation Depth:** {depth}",
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "---",
            "",
        ]

        # Executive Summary
        lines.extend([
            "## Executive Summary",
            "",
            "This report presents the results of a comprehensive multi-agent validation "
            "of the startup idea. Each agent in the pipeline has analyzed different "
            "aspects of the business opportunity.",
            "",
        ])

        # Agent Results
        agent_names = {
            "market_research": "Market Research",
            "pain_point_validator": "Pain Point Validation",
            "solution_fit_analyzer": "Solution Fit Analysis",
            "business_model_validator": "Business Model Validation",
            "gtm_strategist": "Go-to-Market Strategy",
            "report_generator": "Report Generation",
        }

        for agent_type, display_name in agent_names.items():
            result = agent_results.get(agent_type, {})
            lines.extend([
                f"## {display_name}",
                "",
            ])

            if result.get("status") == "completed":
                lines.append("✅ **Status:** Completed successfully")
                # Extract key findings from artifacts
                for artifact in result.get("artifacts", []):
                    if artifact.get("name", "").endswith("_result"):
                        lines.append("")
                        lines.append(f"### Key Findings")
                        lines.append("")
                        # Try to extract text from artifact parts
                        for part in artifact.get("parts", []):
                            if part.get("type") == "text" and part.get("text"):
                                lines.append(part["text"][:2000])
                                break
            elif result.get("status") == "failed":
                lines.append("❌ **Status:** Failed")
                lines.append(f"**Error:** {result.get('error', 'Unknown error')}")
            else:
                lines.append("⚠️ **Status:** Not executed")

            lines.append("")

        # Overall Assessment
        completed = sum(1 for r in agent_results.values() if r.get("status") == "completed")
        total = len(agent_names)
        lines.extend([
            "---",
            "",
            "## Overall Assessment",
            "",
            f"**Agents Completed:** {completed}/{total}",
            "",
        ])

        if completed == total:
            lines.append("🎉 **All validation stages completed successfully.**")
            lines.append("The startup idea has been thoroughly analyzed across all dimensions.")
        elif completed >= total * 0.7:
            lines.append("✅ **Most validation stages completed.**")
            lines.append("The idea shows promise but some areas need further investigation.")
        else:
            lines.append("⚠️ **Validation incomplete.**")
            lines.append("Several critical validation stages could not be completed.")

        return "\n".join(lines)


def load_config(config_path: str) -> Dict[str, Any]:
    """Load configuration from YAML file."""
    if not os.path.exists(config_path):
        logger.warning(f"Config file not found: {config_path}, using defaults")
        return {}

    with open(config_path, "r") as f:
        return yaml.safe_load(f) or {}


async def run_supervisor(
    host: str = "localhost",
    port: int = 8000,
    config_path: Optional[str] = None,
) -> None:
    """Run the supervisor A2A server."""

    # Load config
    config = load_config(config_path) if config_path else {}
    if "a2a" not in config:
        config["a2a"] = {}
    config["a2a"]["host"] = host
    config["a2a"]["supervisor_port"] = port

    # Create supervisor agent
    supervisor = SupervisorAgent(config)
    await supervisor.initialize()

    # Create agent card
    agent_card = create_supervisor_agent_card(f"http://{host}", port)

    # Create A2A server with custom task handler
    server = A2AServer(agent_card, supervisor.handle_validation_request)

    # Create FastAPI app
    app = create_a2a_app(agent_card)

    # Override the server instance in the app
    # We need to replace the default server with our supervisor server
    from a2a.server import A2AServer as ServerClass
    import a2a.server as server_module

    # Store original server for cleanup
    original_server = getattr(server_module, '_server_instance', None)
    server_module._server_instance = server

    # Add shutdown handler
    shutdown_event = asyncio.Event()

    def signal_handler():
        logger.info("Shutdown signal received")
        shutdown_event.set()

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass

    # Run server
    config_uvicorn = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
    )
    uvicorn_server = uvicorn.Server(config_uvicorn)

    # Run server and wait for shutdown
    server_task = asyncio.create_task(uvicorn_server.serve())
    shutdown_task = asyncio.create_task(shutdown_event.wait())

    done, pending = await asyncio.wait(
        [server_task, shutdown_task],
        return_when=asyncio.FIRST_COMPLETED,
    )

    for task in pending:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    await supervisor.shutdown()
    logger.info("Supervisor server stopped")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Supervisor A2A Server")
    parser.add_argument("--host", default="localhost", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--config", help="Path to config YAML file")
    args = parser.parse_args()

    asyncio.run(run_supervisor(args.host, args.port, args.config))


if __name__ == "__main__":
    main()