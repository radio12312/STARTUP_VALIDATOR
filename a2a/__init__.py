"""
A2A (Agent-to-Agent) Protocol Package

Google A2A Protocol implementation for multi-agent communication.
"""

from a2a.protocol import (
    # Core models
    AgentCard,
    AgentCapabilities,
    AgentSkill,
    AgentSkillCategory,
    Task,
    TaskState,
    TaskStatus,
    Message,
    MessageRole,
    MessagePart,
    PartType,
    Artifact,
    ArtifactType,
    ArtifactPart,
    # JSON-RPC
    JSONRPCRequest,
    JSONRPCResponse,
    JSONRPCError,
    JSONRPCException,
    JSONRPCNotification,
    # Task parameters
    TaskSendParams,
    TaskGetParams,
    TaskCancelParams,
    TaskSubscribeParams,
    TaskResubscribeParams,
    TaskPushNotificationConfigParams,
    TaskResult,
    TaskListResult,
    # SSE Events
    TaskStatusUpdateEvent,
    TaskArtifactUpdateEvent,
    TaskMessageEvent,
    SSEEvent,
    # Transport
    TransportType,
    # Helpers
    create_text_part,
    create_data_part,
    create_file_part,
    create_user_message,
    create_agent_message,
    create_text_artifact,
    create_json_artifact,
    create_markdown_artifact,
)

from a2a.agent_card import (
    create_supervisor_agent_card,
    create_market_research_agent_card,
    create_pain_point_validator_agent_card,
    create_solution_fit_analyzer_agent_card,
    create_business_model_validator_agent_card,
    create_gtm_strategist_agent_card,
    create_report_generator_agent_card,
    get_agent_card,
    get_all_agent_cards,
    AGENT_CARD_FACTORIES,
)

from a2a.server import (
    A2AServer,
    TaskStore,
    create_a2a_app,
    run_server,
)

from a2a.client import (
    A2AClient,
    MultiAgentClient,
    A2AClientError,
    A2AConnectionError,
    A2ATaskError,
)

from a2a.supervisor_server import (
    SupervisorAgent,
    run_supervisor,
    main,
)

__version__ = "1.0.0"

__all__ = [
    # Protocol models
    "AgentCard",
    "AgentCapabilities",
    "AgentSkill",
    "AgentSkillCategory",
    "Task",
    "TaskState",
    "TaskStatus",
    "Message",
    "MessageRole",
    "MessagePart",
    "PartType",
    "Artifact",
    "ArtifactType",
    "ArtifactPart",
    "JSONRPCRequest",
    "JSONRPCResponse",
    "JSONRPCError",
    "JSONRPCException",
    "JSONRPCNotification",
    "TaskSendParams",
    "TaskGetParams",
    "TaskCancelParams",
    "TaskSubscribeParams",
    "TaskResubscribeParams",
    "TaskPushNotificationConfigParams",
    "TaskResult",
    "TaskListResult",
    "TaskStatusUpdateEvent",
    "TaskArtifactUpdateEvent",
    "TaskMessageEvent",
    "SSEEvent",
    "TransportType",
    # Helpers
    "create_text_part",
    "create_data_part",
    "create_file_part",
    "create_user_message",
    "create_agent_message",
    "create_text_artifact",
    "create_json_artifact",
    "create_markdown_artifact",
    # Agent cards
    "create_supervisor_agent_card",
    "create_market_research_agent_card",
    "create_pain_point_validator_agent_card",
    "create_solution_fit_analyzer_agent_card",
    "create_business_model_validator_agent_card",
    "create_gtm_strategist_agent_card",
    "create_report_generator_agent_card",
    "get_agent_card",
    "get_all_agent_cards",
    "AGENT_CARD_FACTORIES",
    # Server
    "A2AServer",
    "TaskStore",
    "create_a2a_app",
    "run_server",
    # Client
    "A2AClient",
    "MultiAgentClient",
    "A2AClientError",
    "A2AConnectionError",
    "A2ATaskError",
    # Supervisor
    "SupervisorAgent",
    "run_supervisor",
    "main",
]