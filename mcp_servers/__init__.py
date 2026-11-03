"""
MCP Servers Package

Provides Model Context Protocol (MCP) server implementations for:
- Web Search (SerpAPI + DuckDuckGo)
- Financial Calculator
- File Operations (sandboxed)
- Vector Database (ChromaDB)
"""

from .base import (
    MCPServerBase,
    MCPServer,
    Tool,
    Resource,
    Prompt,
    JSONRPCRequest,
    JSONRPCResponse,
    JSONRPCError,
)

from .web_search import WebSearchServer
from .calculator import CalculatorServer
from .file_ops import FileOpsServer
from .vector_db import VectorDBServer
from .launcher import MCPLauncher, ServerConfig, main

__all__ = [
    # Base classes
    "MCPServerBase",
    "MCPServer",
    "Tool",
    "Resource",
    "Prompt",
    "JSONRPCRequest",
    "JSONRPCResponse",
    "JSONRPCError",
    # Server implementations
    "WebSearchServer",
    "CalculatorServer",
    "FileOpsServer",
    "VectorDBServer",
    # Launcher
    "MCPLauncher",
    "ServerConfig",
    "main",
]

__version__ = "1.0.0"