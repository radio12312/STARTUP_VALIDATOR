"""
Tools Package

Provides MCP client wrapper for agents to call tools on MCP servers.
"""

from .mcp_client import (
    AgentMCPClient,
    JSONRPCClient,
    ServerConfig,
    MCPClientError,
    MCPConnectionError,
    MCPToolError,
    create_mcp_client,
    DEFAULT_SERVERS,
)

__all__ = [
    "AgentMCPClient",
    "JSONRPCClient",
    "ServerConfig",
    "MCPClientError",
    "MCPConnectionError",
    "MCPToolError",
    "create_mcp_client",
    "DEFAULT_SERVERS",
]

__version__ = "1.0.0"