"""
Test Agent for Development

A simple test agent that implements the A2A protocol for development and testing.
Can be run standalone to test A2A communication.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from typing import AsyncGenerator, Dict, Any

import uvicorn

from a2a import (
    AgentCard,
    AgentCapabilities,
    AgentSkill,
    AgentSkillCategory,
    Message,
    MessagePart,
    MessageRole,
    PartType,
    Task,
    TaskState,
    TaskStatus,
    Artifact,
    ArtifactType,
    ArtifactPart,
    A2AServer,
    create_a2a_app,
    create_text_part,
    create_data_part,
    create_text_artifact,
    create_json_artifact,
)

logger = logging.getLogger(__name__)


class TestAgent:
    """Simple test agent that echoes messages and simulates processing."""

    def __init__(self, name: str = "Test Agent", description: str = "A test agent for A2A development"):
        self.name = name
        self.description = description

    async def handle_task(self, task: Task, message: Message) -> AsyncGenerator[Task, None]:
        """Handle incoming task - echo back with processing simulation."""
        logger.info(f"Received task {task.id} with message: {message}")

        # Update status - working
        task.update_status(TaskState.WORKING, "Processing message...", 0.2)
        yield task

        # Simulate some processing time
        await asyncio.sleep(1)

        # Create response based on message content
        response_parts = []

        for part in message.parts:
            if part.type == PartType.TEXT:
                response_parts.append(create_text_part(f"Echo: {part.text}"))
            elif part.type == PartType.DATA:
                response_parts.append(create_data_part({
                    "echo": part.data,
                    "processed": True,
                    "agent": self.name,
                }))

        response_message = Message(
            role=MessageRole.AGENT,
            parts=response_parts,
            taskId=task.id,
            contextId=task.contextId,
        )
        task.add_message(response_message)

        # Add artifact
        artifact = create_text_artifact(
            name="response",
            text=f"Processed by {self.name}",
            description="Test agent response"
        )
        task.add_artifact(artifact)

        # Complete
        task.update_status(TaskState.COMPLETED, "Task completed successfully", 1.0)
        yield task


async def run_test_agent(
    host: str = "localhost",
    port: int = 8080,
    name: str = "Test Agent",
) -> None:
    """Run a test A2A agent server."""

    # Create agent card
    skills = [
        AgentSkill(
            id="echo",
            name="Echo",
            description="Echo back the input message",
            tags=["echo", "test"],
            categories=[AgentSkillCategory.COMMUNICATION],
            examples=["Echo hello world", "Echo test data"],
            inputModes=["text", "data"],
            outputModes=["text", "data"],
        ),
        AgentSkill(
            id="process",
            name="Process Data",
            description="Process JSON data and return result",
            tags=["process", "data", "transform"],
            categories=[AgentSkillCategory.DATA_PROCESSING],
            examples=["Process user data", "Transform input"],
            inputModes=["data"],
            outputModes=["data", "text"],
        ),
    ]

    agent_card = AgentCard(
        name=name,
        description=f"Test agent for A2A development - {name}",
        url=f"http://{host}:{port}",
        version="1.0.0",
        protocolVersion="1.0",
        capabilities=AgentCapabilities(
            streaming=True,
            pushNotifications=False,
            stateTransitionHistory=True,
            multiTurn=True,
            parallelTasks=False,
        ),
        skills=skills,
        defaultInputModes=["text", "data"],
        defaultOutputModes=["text", "data"],
    )

    # Create agent instance
    agent = TestAgent(name, agent_card.description)

    # Create A2A server with custom handler
    server = A2AServer(agent_card, agent.handle_task)

    # Create FastAPI app
    app = create_a2a_app(agent_card)

    # Replace server instance
    import a2a.server as server_module
    server_module._server_instance = server

    # Run server
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    uvicorn_server = uvicorn.Server(config)

    logger.info(f"Starting {name} on http://{host}:{port}")

    # Handle shutdown
    shutdown_event = asyncio.Event()

    def signal_handler():
        logger.info("Shutdown signal received")
        shutdown_event.set()

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            pass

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

    logger.info(f"{name} stopped")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Test A2A Agent")
    parser.add_argument("--host", default="localhost", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8080, help="Port to bind to")
    parser.add_argument("--name", default="Test Agent", help="Agent name")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    asyncio.run(run_test_agent(args.host, args.port, args.name))


if __name__ == "__main__":
    main()