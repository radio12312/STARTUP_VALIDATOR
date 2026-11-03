"""
MCP Client Wrapper for Agents

Provides a high-level async client for agents to call tools on MCP servers
via HTTP JSON-RPC. Supports all 4 servers: web_search, calculator, file_ops, vector_db.
"""

import asyncio
import json
import uuid
from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass
from contextlib import asynccontextmanager

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


@dataclass
class ServerConfig:
    """Configuration for an MCP server."""
    name: str
    host: str = "localhost"
    port: int = 8000
    enabled: bool = True
    timeout: float = 60.0  # Per-server timeout override

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"


# Default server configurations
DEFAULT_SERVERS = [
    ServerConfig(name="web_search", port=8101, timeout=60.0),
    ServerConfig(name="calculator", port=8102, timeout=60.0),
    ServerConfig(name="file_ops", port=8103, timeout=300.0),
    ServerConfig(name="vector_db", port=8104, timeout=120.0),
]


class MCPClientError(Exception):
    """Base exception for MCP client errors."""
    pass


class MCPConnectionError(MCPClientError):
    """Raised when connection to MCP server fails."""
    pass


class MCPToolError(MCPClientError):
    """Raised when tool execution fails."""
    pass


class JSONRPCClient:
    """Low-level JSON-RPC 2.0 client over HTTP."""

    def __init__(self, base_url: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self):
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=2),
        retry=retry_if_exception_type((httpx.ConnectError, httpx.TimeoutException))
    )
    async def _request(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Send JSON-RPC request with retry logic."""
        client = await self._get_client()
        
        request_id = str(uuid.uuid4())
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            "id": request_id
        }

        try:
            response = await client.post(f"{self.base_url}/", json=payload, timeout=httpx.Timeout(self.timeout))
            response.raise_for_status()
            data = response.json()
            
            if "error" in data and data["error"] is not None:
                error = data["error"]
                code = error.get('code', 'unknown') if isinstance(error, dict) else 'unknown'
                message = error.get('message', str(error)) if isinstance(error, dict) else str(error)
                raise MCPToolError(f"JSON-RPC error {code}: {message}")
            
            return data.get("result")
            
        except httpx.ConnectError as e:
            raise MCPConnectionError(f"Cannot connect to {self.base_url}: {e}")
        except httpx.TimeoutException as e:
            raise MCPConnectionError(f"Request timeout to {self.base_url}: {e}")
        except httpx.HTTPStatusError as e:
            raise MCPConnectionError(f"HTTP error {e.response.status_code}: {e.response.text}")

    async def initialize(self) -> Dict[str, Any]:
        """Initialize connection to server."""
        return await self._request("initialize")

    async def list_tools(self) -> List[Dict[str, Any]]:
        """List available tools on the server."""
        result = await self._request("tools/list")
        return result.get("tools", [])

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Call a tool on the server."""
        result = await self._request("tools/call", {"name": name, "arguments": arguments})
        content = result.get("content", [])
        if content and isinstance(content, list) and len(content) > 0:
            text = content[0].get("text", "{}")
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
        return result

    async def list_resources(self) -> List[Dict[str, Any]]:
        """List available resources."""
        result = await self._request("resources/list")
        return result.get("resources", [])

    async def read_resource(self, uri: str) -> Any:
        """Read a resource by URI."""
        result = await self._request("resources/read", {"uri": uri})
        contents = result.get("contents", [])
        if contents:
            return contents[0].get("text")
        return None

    async def list_prompts(self) -> List[Dict[str, Any]]:
        """List available prompts."""
        result = await self._request("prompts/list")
        return result.get("prompts", [])

    async def get_prompt(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        """Get a prompt by name."""
        return await self._request("prompts/get", {"name": name, "arguments": arguments or {}})

    async def health_check(self) -> Dict[str, Any]:
        """Check server health."""
        client = await self._get_client()
        response = await client.get(f"{self.base_url}/health")
        response.raise_for_status()
        return response.json()

    async def get_capabilities(self) -> Dict[str, Any]:
        """Get server capabilities."""
        client = await self._get_client()
        response = await client.get(f"{self.base_url}/capabilities")
        response.raise_for_status()
        return response.json()


class AgentMCPClient:
    """
    High-level MCP client for agents.
    
    Provides convenient methods for all 4 MCP servers:
    - web_search: search, fetch, extract
    - calculator: calculate, npv, irr, unit_economics, financial_model, breakeven, roi, payback_period
    - file_ops: read, write, list, search, mkdir, delete, copy, move, exists, stat
    - vector_db: store, retrieve, get, delete, count, list_collections, create_collection, delete_collection
    """

    def __init__(
        self,
        servers: Optional[List[ServerConfig]] = None,
        timeout: float = 300.0
    ):
        self.servers = {s.name: s for s in (servers or DEFAULT_SERVERS)}
        self._clients: Dict[str, JSONRPCClient] = {}
        self.timeout = timeout

    def _get_client(self, server_name: str) -> JSONRPCClient:
        """Get or create client for a server."""
        if server_name not in self._clients:
            server = self.servers.get(server_name)
            if not server:
                raise MCPClientError(f"Unknown server: {server_name}")
            if not server.enabled:
                raise MCPClientError(f"Server {server_name} is disabled")
            # Use server-specific timeout if set, otherwise fall back to default
            timeout = server.timeout if server.timeout > 0 else self.timeout
            self._clients[server_name] = JSONRPCClient(server.base_url, timeout)
        return self._clients[server_name]

    async def close(self):
        """Close all client connections."""
        for client in self._clients.values():
            await client.close()
        self._clients.clear()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    # --- Generic methods ---

    async def initialize(self, server_name: str) -> Dict[str, Any]:
        """Initialize a specific server."""
        client = self._get_client(server_name)
        return await client.initialize()

    async def list_tools(self, server_name: str) -> List[Dict[str, Any]]:
        """List tools for a specific server."""
        client = self._get_client(server_name)
        return await client.list_tools()

    async def health_check(self, server_name: str) -> Dict[str, Any]:
        """Check health of a specific server."""
        client = self._get_client(server_name)
        return await client.health_check()

    async def check_all_servers(self) -> Dict[str, Dict[str, Any]]:
        """Check health of all enabled servers."""
        results = {}
        for name in self.servers:
            if self.servers[name].enabled:
                try:
                    results[name] = await self.health_check(name)
                    results[name]["healthy"] = True
                except Exception as e:
                    results[name] = {"healthy": False, "error": str(e)}
        return results

    # --- Web Search Server (port 8101) ---

    async def web_search(
        self,
        query: str,
        num_results: int = 10,
        source: str = "auto"
    ) -> List[Dict[str, Any]]:
        """Search the web using SerpAPI or DuckDuckGo."""
        client = self._get_client("web_search")
        return await client.call_tool("search", {
            "query": query,
            "num_results": num_results,
            "source": source
        })

    async def web_fetch(self, url: str, extract_text: bool = True) -> Dict[str, Any]:
        """Fetch and extract content from a URL."""
        client = self._get_client("web_search")
        return await client.call_tool("fetch", {
            "url": url,
            "extract_text": extract_text
        })

    async def web_extract(self, url: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Extract structured data from a URL using a schema."""
        client = self._get_client("web_search")
        return await client.call_tool("extract", {
            "url": url,
            "schema": schema
        })

    # --- Calculator Server (port 8102) ---

    async def calculate(self, expression: str) -> Dict[str, Any]:
        """Evaluate a mathematical expression safely."""
        client = self._get_client("calculator")
        return await client.call_tool("calculate", {"expression": expression})

    async def npv(
        self,
        cash_flows: List[float],
        rate: float,
        initial_investment: float = 0
    ) -> Dict[str, Any]:
        """Calculate Net Present Value."""
        client = self._get_client("calculator")
        return await client.call_tool("npv", {
            "cash_flows": cash_flows,
            "rate": rate,
            "initial_investment": initial_investment
        })

    async def irr(self, cash_flows: List[float], guess: float = 0.1) -> Dict[str, Any]:
        """Calculate Internal Rate of Return."""
        client = self._get_client("calculator")
        return await client.call_tool("irr", {
            "cash_flows": cash_flows,
            "guess": guess
        })

    async def unit_economics(
        self,
        revenue_per_unit: float,
        variable_cost_per_unit: float,
        fixed_costs: float,
        units_sold: float,
        cac: float = 0,
        ltv: float = 0,
        churn_rate: float = 0
    ) -> Dict[str, Any]:
        """Calculate unit economics for a business."""
        client = self._get_client("calculator")
        return await client.call_tool("unit_economics", {
            "revenue_per_unit": revenue_per_unit,
            "variable_cost_per_unit": variable_cost_per_unit,
            "fixed_costs": fixed_costs,
            "units_sold": units_sold,
            "cac": cac,
            "ltv": ltv,
            "churn_rate": churn_rate
        })

    async def financial_model(
        self,
        revenue: float,
        revenue_growth_rate: float,
        gross_margin: float,
        operating_expenses: float,
        opex_growth_rate: float = 0,
        months: int = 12,
        tax_rate: float = 0.21
    ) -> Dict[str, Any]:
        """Build a financial projection model."""
        client = self._get_client("calculator")
        return await client.call_tool("financial_model", {
            "revenue": revenue,
            "revenue_growth_rate": revenue_growth_rate,
            "gross_margin": gross_margin,
            "operating_expenses": operating_expenses,
            "opex_growth_rate": opex_growth_rate,
            "months": months,
            "tax_rate": tax_rate
        })

    async def breakeven(
        self,
        fixed_costs: float,
        price_per_unit: float,
        variable_cost_per_unit: float
    ) -> Dict[str, Any]:
        """Calculate breakeven point."""
        client = self._get_client("calculator")
        return await client.call_tool("breakeven", {
            "fixed_costs": fixed_costs,
            "price_per_unit": price_per_unit,
            "variable_cost_per_unit": variable_cost_per_unit
        })

    async def roi(self, gain: float, cost: float) -> Dict[str, Any]:
        """Calculate Return on Investment."""
        client = self._get_client("calculator")
        return await client.call_tool("roi", {"gain": gain, "cost": cost})

    async def payback_period(
        self,
        initial_investment: float,
        cash_flows: List[float]
    ) -> Dict[str, Any]:
        """Calculate payback period for an investment."""
        client = self._get_client("calculator")
        return await client.call_tool("payback_period", {
            "initial_investment": initial_investment,
            "cash_flows": cash_flows
        })

    # --- File Operations Server (port 8103) ---

    async def file_read(
        self,
        path: str,
        encoding: str = "utf-8",
        max_size: int = 1048576
    ) -> Dict[str, Any]:
        """Read file contents."""
        client = self._get_client("file_ops")
        return await client.call_tool("read", {
            "path": path,
            "encoding": encoding,
            "max_size": max_size
        })

    async def file_write(
        self,
        path: str,
        content: str,
        encoding: str = "utf-8",
        create_dirs: bool = True
    ) -> Dict[str, Any]:
        """Write content to a file."""
        client = self._get_client("file_ops")
        return await client.call_tool("write", {
            "path": path,
            "content": content,
            "encoding": encoding,
            "create_dirs": create_dirs
        })

    async def file_list(
        self,
        directory: str = ".",
        recursive: bool = False,
        pattern: Optional[str] = None
    ) -> Dict[str, Any]:
        """List directory contents."""
        client = self._get_client("file_ops")
        return await client.call_tool("list", {
            "directory": directory,
            "recursive": recursive,
            "pattern": pattern
        })

    async def file_search(
        self,
        pattern: str,
        directory: str = "."
    ) -> Dict[str, Any]:
        """Search for files matching a pattern."""
        client = self._get_client("file_ops")
        return await client.call_tool("search", {
            "pattern": pattern,
            "directory": directory
        })

    async def file_mkdir(self, path: str, parents: bool = True) -> Dict[str, Any]:
        """Create directory."""
        client = self._get_client("file_ops")
        return await client.call_tool("mkdir", {
            "path": path,
            "parents": parents
        })

    async def file_delete(self, path: str, recursive: bool = False) -> Dict[str, Any]:
        """Delete file or directory."""
        client = self._get_client("file_ops")
        return await client.call_tool("delete", {
            "path": path,
            "recursive": recursive
        })

    async def file_copy(
        self,
        src: str,
        dst: str,
        overwrite: bool = False
    ) -> Dict[str, Any]:
        """Copy file or directory."""
        client = self._get_client("file_ops")
        return await client.call_tool("copy", {
            "src": src,
            "dst": dst,
            "overwrite": overwrite
        })

    async def file_move(
        self,
        src: str,
        dst: str,
        overwrite: bool = False
    ) -> Dict[str, Any]:
        """Move/rename file or directory."""
        client = self._get_client("file_ops")
        return await client.call_tool("move", {
            "src": src,
            "dst": dst,
            "overwrite": overwrite
        })

    async def file_exists(self, path: str) -> Dict[str, Any]:
        """Check if path exists."""
        client = self._get_client("file_ops")
        return await client.call_tool("exists", {"path": path})

    async def file_stat(self, path: str) -> Dict[str, Any]:
        """Get file/directory statistics."""
        client = self._get_client("file_ops")
        return await client.call_tool("stat", {"path": path})

    # --- Vector DB Server (port 8104) ---

    async def vector_store(
        self,
        collection: str,
        documents: List[str],
        metadatas: Optional[List[Dict[str, Any]]] = None,
        ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Store documents in a collection."""
        client = self._get_client("vector_db")
        return await client.call_tool("store", {
            "collection": collection,
            "documents": documents,
            "metadatas": metadatas,
            "ids": ids
        })

    async def vector_retrieve(
        self,
        collection: str,
        query: str,
        k: int = 5,
        filter: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Retrieve similar documents from a collection."""
        client = self._get_client("vector_db")
        return await client.call_tool("retrieve", {
            "collection": collection,
            "query": query,
            "k": k,
            "filter": filter
        })

    async def vector_get(
        self,
        collection: str,
        ids: List[str]
    ) -> Dict[str, Any]:
        """Get documents by IDs."""
        client = self._get_client("vector_db")
        return await client.call_tool("get", {
            "collection": collection,
            "ids": ids
        })

    async def vector_delete(
        self,
        collection: str,
        ids: Optional[List[str]] = None,
        filter: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Delete documents from a collection."""
        client = self._get_client("vector_db")
        return await client.call_tool("delete", {
            "collection": collection,
            "ids": ids,
            "filter": filter
        })

    async def vector_count(self, collection: str) -> Dict[str, Any]:
        """Count documents in a collection."""
        client = self._get_client("vector_db")
        return await client.call_tool("count", {"collection": collection})

    async def vector_list_collections(self) -> Dict[str, Any]:
        """List all collections."""
        client = self._get_client("vector_db")
        return await client.call_tool("list_collections", {})

    async def vector_create_collection(
        self,
        name: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Create a new collection."""
        client = self._get_client("vector_db")
        return await client.call_tool("create_collection", {
            "name": name,
            "metadata": metadata
        })

    async def vector_delete_collection(self, name: str) -> Dict[str, Any]:
        """Delete a collection."""
        client = self._get_client("vector_db")
        return await client.call_tool("delete_collection", {"name": name})


# Convenience function for quick client creation
async def create_mcp_client(
    servers: Optional[List[ServerConfig]] = None,
    timeout: float = 30.0
) -> AgentMCPClient:
    """Create and initialize an AgentMCPClient."""
    client = AgentMCPClient(servers, timeout)
    # Verify all servers are reachable
    await client.check_all_servers()
    return client