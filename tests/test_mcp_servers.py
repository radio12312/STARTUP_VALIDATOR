"""
Integration Tests for MCP Servers

Tests covering:
1. Each server's initialize and list_tools
2. Web Search: search, fetch, extract tools
3. Calculator: calculate, npv, irr, unit_economics, financial_model, breakeven, roi, payback_period
4. File Operations: read, write, list, search, mkdir, delete, copy, move, exists, stat (sandboxed)
5. Vector DB: store, retrieve, get, delete, count, list_collections, create_collection, delete_collection
6. AgentMCPClient wrapper integration
"""

from __future__ import annotations

import asyncio
import json
import tempfile
import shutil
import time
import subprocess
import sys
import os
from pathlib import Path
from typing import AsyncGenerator, Dict, Any, List

import pytest
import httpx

from tools import (
    AgentMCPClient,
    JSONRPCClient,
    ServerConfig as ClientServerConfig,
    MCPConnectionError,
    MCPToolError,
    create_mcp_client,
    DEFAULT_SERVERS,
)

# Test configuration
TEST_WORKSPACE = "./test_workspace"
TEST_CHROMA_DIR = "./test_chroma_db"


# --- Helper Functions ---

async def wait_for_server(url: str, timeout: int = 180) -> bool:
    """Wait for server to be ready."""
    start = time.time()
    async with httpx.AsyncClient(timeout=10.0) as client:
        while time.time() - start < timeout:
            try:
                resp = await client.get(f"{url}/health")
                if resp.status_code == 200:
                    # Also test JSON-RPC to ensure server is fully ready
                    rpc_resp = await client.post(
                        url + "/",
                        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
                        timeout=10.0
                    )
                    if rpc_resp.status_code == 200:
                        return True
            except Exception:
                pass
            await asyncio.sleep(1.0)
    return False


class MCPTestServerManager:
    """Manages test server lifecycle using subprocess."""
    
    def __init__(self):
        self.processes = {}
        self.started = False
        
    async def start_all(self):
        """Start all test servers as subprocesses."""
        if self.started:
            return
        
        # Cleanup any existing test directories
        for path in [TEST_WORKSPACE, TEST_CHROMA_DIR]:
            p = Path(path)
            if p.exists():
                shutil.rmtree(p)
            p.mkdir(parents=True, exist_ok=True)
        
        # Start servers as subprocesses
        servers = [
            ("mcp_servers.web_search:app", 8101),
            ("mcp_servers.calculator:app", 8102),
            ("mcp_servers.file_ops:app", 8103),
            ("mcp_servers.vector_db:app", 8104),
        ]
        
        for module, port in servers:
            cmd = [
                sys.executable, "-m", "uvicorn",
                module,
                "--host", "localhost",
                "--port", str(port),
                "--log-level", "warning"
            ]
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={**os.environ, "PYTHONPATH": "C:/Users/gorre/OneDrive/Desktop/Software_AI_AGENTS/startup_agent_system"}
            )
            self.processes[port] = proc
            print(f"Started {module} on port {port} (PID: {proc.pid})")
        
        # Wait for all servers to be ready
        urls = {
            "web_search": "http://localhost:8101",
            "calculator": "http://localhost:8102",
            "file_ops": "http://localhost:8103",
            "vector_db": "http://localhost:8104",
        }
        
        # Use longer timeout for file_ops on Windows
        timeouts = {
            "web_search": 60,
            "calculator": 60,
            "file_ops": 180,
            "vector_db": 120,
        }
        
        for name, url in urls.items():
            ready = await wait_for_server(url, timeout=timeouts.get(name, 120))
            if not ready:
                # Print server logs for debugging
                for port, proc in self.processes.items():
                    if proc.poll() is not None:
                        stdout, stderr = proc.communicate()
                        print(f"Server on port {port} failed:")
                        print(stderr.decode()[:1000])
                raise RuntimeError(f"Server {name} at {url} did not start in time")
            print(f"✓ {name} server ready at {url}")
        
        self.started = True
        
    def stop_all(self):
        """Stop all test servers."""
        if self.started:
            for port, proc in self.processes.items():
                print(f"Stopping server on port {port} (PID: {proc.pid})...")
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                print(f"Stopped server on port {port}")
            
            # Cleanup test directories
            for path in [TEST_WORKSPACE, TEST_CHROMA_DIR]:
                p = Path(path)
                if p.exists():
                    shutil.rmtree(p)
            
            self.started = False
    
    async def __aenter__(self):
        await self.start_all()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self.stop_all()


# Global server manager for test session
_server_manager: MCPTestServerManager = None


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
async def mcp_servers():
    """Start MCP servers once for entire test session."""
    global _server_manager
    
    _server_manager = MCPTestServerManager()
    await _server_manager.start_all()
    
    yield _server_manager
    
    _server_manager.stop_all()


@pytest.fixture
async def mcp_client(mcp_servers):
    """Create MCP client connected to test servers."""
    servers = [
        ClientServerConfig(name="web_search", port=8101, timeout=60.0),
        ClientServerConfig(name="calculator", port=8102, timeout=60.0),
        ClientServerConfig(name="file_ops", port=8103, timeout=300.0),
        ClientServerConfig(name="vector_db", port=8104, timeout=120.0),
    ]
    client = AgentMCPClient(servers=servers, timeout=300.0)
    yield client
    await client.close()


# --- Test Classes ---

class TestServerInitialization:
    """Tests for server initialization and tool listing."""

    @pytest.mark.asyncio
    async def test_web_search_initialize(self, mcp_servers):
        """Test web search server initialization."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8101/",
                json={"jsonrpc": "2.0", "method": "initialize", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["jsonrpc"] == "2.0"
            assert "result" in data
            result = data["result"]
            assert result["protocolVersion"] == "2024-11-05"
            assert result["serverInfo"]["name"] == "web_search"

    @pytest.mark.asyncio
    async def test_calculator_initialize(self, mcp_servers):
        """Test calculator server initialization."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8102/",
                json={"jsonrpc": "2.0", "method": "initialize", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["result"]["serverInfo"]["name"] == "calculator"

    @pytest.mark.asyncio
    async def test_file_ops_initialize(self, mcp_servers):
        """Test file ops server initialization."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8103/",
                json={"jsonrpc": "2.0", "method": "initialize", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["result"]["serverInfo"]["name"] == "file_ops"

    @pytest.mark.asyncio
    async def test_vector_db_initialize(self, mcp_servers):
        """Test vector DB server initialization."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8104/",
                json={"jsonrpc": "2.0", "method": "initialize", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["result"]["serverInfo"]["name"] == "vector_db"

    @pytest.mark.asyncio
    async def test_web_search_list_tools(self, mcp_servers):
        """Test web search list_tools."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8101/",
                json={"jsonrpc": "2.0", "method": "tools/list", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            tools = data["result"]["tools"]
            tool_names = [t["name"] for t in tools]
            assert "search" in tool_names
            assert "fetch" in tool_names
            assert "extract" in tool_names

    @pytest.mark.asyncio
    async def test_calculator_list_tools(self, mcp_servers):
        """Test calculator list_tools."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8102/",
                json={"jsonrpc": "2.0", "method": "tools/list", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            tools = data["result"]["tools"]
            tool_names = [t["name"] for t in tools]
            expected = ["calculate", "npv", "irr", "unit_economics", "financial_model", 
                       "breakeven", "roi", "payback_period"]
            for e in expected:
                assert e in tool_names, f"Missing tool: {e}"

    @pytest.mark.asyncio
    async def test_file_ops_list_tools(self, mcp_servers):
        """Test file ops list_tools."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8103/",
                json={"jsonrpc": "2.0", "method": "tools/list", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            tools = data["result"]["tools"]
            tool_names = [t["name"] for t in tools]
            expected = ["read", "write", "list", "search", "mkdir", "delete", 
                       "copy", "move", "exists", "stat"]
            for e in expected:
                assert e in tool_names, f"Missing tool: {e}"

    @pytest.mark.asyncio
    async def test_vector_db_list_tools(self, mcp_servers):
        """Test vector DB list_tools."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "http://localhost:8104/",
                json={"jsonrpc": "2.0", "method": "tools/list", "id": 1}
            )
            assert resp.status_code == 200
            data = resp.json()
            tools = data["result"]["tools"]
            tool_names = [t["name"] for t in tools]
            expected = ["store", "retrieve", "get", "delete", "count", 
                       "list_collections", "create_collection", "delete_collection"]
            for e in expected:
                assert e in tool_names, f"Missing tool: {e}"


class TestWebSearchServer:
    """Tests for Web Search MCP Server."""

    @pytest.mark.asyncio
    async def test_search_duckduckgo(self, mcp_client):
        """Test web search with DuckDuckGo (no API key needed)."""
        results = await mcp_client.web_search("Python programming", num_results=3, source="duckduckgo")
        assert isinstance(results, list)
        assert len(results) <= 3
        if results:
            assert "title" in results[0]
            assert "url" in results[0]
            assert "snippet" in results[0]

    @pytest.mark.asyncio
    async def test_fetch_url(self, mcp_client):
        """Test fetching a URL."""
        result = await mcp_client.web_fetch("https://example.com", extract_text=True)
        assert "url" in result
        assert "status_code" in result
        assert result["status_code"] == 200
        assert "text" in result or "html" in result

    @pytest.mark.asyncio
    async def test_extract_structured(self, mcp_client):
        """Test structured extraction from URL."""
        schema = {
            "type": "object",
            "properties": {
                "title": {"type": "string", "selector": "h1"},
            }
        }
        result = await mcp_client.web_extract("https://example.com", schema)
        assert "url" in result
        assert "extracted" in result


class TestCalculatorServer:
    """Tests for Calculator MCP Server."""

    @pytest.mark.asyncio
    async def test_calculate(self, mcp_client):
        """Test basic calculation."""
        result = await mcp_client.calculate("2 + 2 * 3")
        assert result["result"] == 8

    @pytest.mark.asyncio
    async def test_calculate_complex(self, mcp_client):
        """Test complex calculation."""
        result = await mcp_client.calculate("(10 + 5) * 2 / 3")
        assert result["result"] == 10

    @pytest.mark.asyncio
    async def test_calculate_invalid(self, mcp_client):
        """Test calculation with invalid expression."""
        with pytest.raises(MCPToolError):
            await mcp_client.calculate("__import__('os').system('ls')")

    @pytest.mark.asyncio
    async def test_npv(self, mcp_client):
        """Test NPV calculation."""
        result = await mcp_client.npv(
            cash_flows=[100, 200, 300, 400, 500],
            rate=0.1,
            initial_investment=1000
        )
        assert "npv" in result
        assert isinstance(result["npv"], float)
        assert result["rate"] == 0.1
        assert result["initial_investment"] == 1000

    @pytest.mark.asyncio
    async def test_irr(self, mcp_client):
        """Test IRR calculation."""
        result = await mcp_client.irr(cash_flows=[-1000, 300, 400, 500, 600])
        assert "irr" in result
        assert isinstance(result["irr"], float)
        assert "irr_percent" in result

    @pytest.mark.asyncio
    async def test_unit_economics(self, mcp_client):
        """Test unit economics calculation."""
        result = await mcp_client.unit_economics(
            revenue_per_unit=100,
            variable_cost_per_unit=30,
            fixed_costs=5000,
            units_sold=200,
            cac=50,
            churn_rate=0.05
        )
        assert "unit_economics" in result
        assert "breakeven" in result
        assert "customer_metrics" in result
        ue = result["unit_economics"]
        assert ue["contribution_margin"] == 70
        assert ue["net_profit"] == 9000  # 70 * 200 - 5000

    @pytest.mark.asyncio
    async def test_financial_model(self, mcp_client):
        """Test financial model projection."""
        result = await mcp_client.financial_model(
            revenue=10000,
            revenue_growth_rate=0.1,
            gross_margin=0.7,
            operating_expenses=5000,
            months=6
        )
        assert "projections" in result
        assert "summary" in result
        assert len(result["projections"]) == 6
        assert result["projections"][0]["revenue"] == 10000

    @pytest.mark.asyncio
    async def test_breakeven(self, mcp_client):
        """Test breakeven calculation."""
        result = await mcp_client.breakeven(
            fixed_costs=10000,
            price_per_unit=100,
            variable_cost_per_unit=60
        )
        assert result["breakeven_units"] == 250
        assert result["breakeven_revenue"] == 25000

    @pytest.mark.asyncio
    async def test_roi(self, mcp_client):
        """Test ROI calculation."""
        result = await mcp_client.roi(gain=15000, cost=10000)
        assert result["roi"] == 0.5
        assert result["roi_percent"] == 50.0

    @pytest.mark.asyncio
    async def test_payback_period(self, mcp_client):
        """Test payback period calculation."""
        result = await mcp_client.payback_period(
            initial_investment=10000,
            cash_flows=[2000, 3000, 4000, 5000]
        )
        assert result["payback_achieved"] is True
        assert result["payback_period_months"] is not None


class TestFileOpsServer:
    """Tests for File Operations MCP Server (sandboxed)."""

    async def _cleanup(self, mcp_client, *paths):
        """Clean up test files."""
        for path in paths:
            try:
                await mcp_client.file_delete(path, recursive=True)
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_write_and_read(self, mcp_client):
        """Test write and read file."""
        await self._cleanup(mcp_client, "test_write_read.txt")
        content = "Hello, MCP World!"
        write_result = await mcp_client.file_write("test_write_read.txt", content)
        assert write_result["created"] is True
        
        read_result = await mcp_client.file_read("test_write_read.txt")
        assert read_result["content"] == content
        await self._cleanup(mcp_client, "test_write_read.txt")

    @pytest.mark.asyncio
    async def test_write_create_dirs(self, mcp_client):
        """Test write with directory creation."""
        await self._cleanup(mcp_client, "subdir_write_create")
        result = await mcp_client.file_write("subdir_write_create/nested/file.txt", "nested content")
        assert result["created"] is True
        
        read_result = await mcp_client.file_read("subdir_write_create/nested/file.txt")
        assert read_result["content"] == "nested content"
        await self._cleanup(mcp_client, "subdir_write_create")

    @pytest.mark.asyncio
    async def test_list_directory(self, mcp_client):
        """Test list directory contents."""
        await self._cleanup(mcp_client, "list_test_dir")
        await mcp_client.file_mkdir("list_test_dir")
        await mcp_client.file_write("list_test_dir/file1.txt", "content1")
        await mcp_client.file_write("list_test_dir/file2.txt", "content2")
        await mcp_client.file_mkdir("list_test_dir/subdir")
        
        result = await mcp_client.file_list("list_test_dir")
        assert result["count"] >= 3
        names = [f["name"] for f in result["files"]]
        assert "file1.txt" in names
        assert "file2.txt" in names
        assert "subdir" in names
        await self._cleanup(mcp_client, "list_test_dir")

    @pytest.mark.asyncio
    async def test_list_recursive(self, mcp_client):
        """Test recursive directory listing."""
        import os
        await self._cleanup(mcp_client, "recursive_test")
        root_path = os.path.join("recursive_test", "root.txt")
        nested_path = os.path.join("recursive_test", "sub", "nested.txt")
        await mcp_client.file_write(root_path, "root")
        await mcp_client.file_write(nested_path, "nested")
        
        result = await mcp_client.file_list("recursive_test", recursive=True)
        assert result["count"] >= 2
        paths = [f["path"] for f in result["files"]]
        # Normalize paths for cross-platform comparison
        normalized_paths = [p.replace("\\", "/") for p in paths]
        assert "recursive_test/root.txt" in normalized_paths
        assert "recursive_test/sub/nested.txt" in normalized_paths
        await self._cleanup(mcp_client, "recursive_test")

    @pytest.mark.asyncio
    async def test_search_files(self, mcp_client):
        """Test file search with glob pattern."""
        await self._cleanup(mcp_client, "search_test")
        await mcp_client.file_mkdir("search_test")
        await mcp_client.file_write("search_test/test.py", "python")
        await mcp_client.file_write("search_test/test.txt", "text")
        await mcp_client.file_write("search_test/other.md", "markdown")
        
        result = await mcp_client.file_search("search_test/*.txt")
        assert result["count"] >= 1
        names = [m["name"] for m in result["matches"]]
        assert "test.txt" in names
        await self._cleanup(mcp_client, "search_test")

    @pytest.mark.asyncio
    async def test_mkdir(self, mcp_client):
        """Test directory creation."""
        await self._cleanup(mcp_client, "mkdir_test_newdir")
        result = await mcp_client.file_mkdir("mkdir_test_newdir")
        assert result["created"] is True
        
        # Create again - should not fail
        result2 = await mcp_client.file_mkdir("mkdir_test_newdir")
        assert result2["created"] is False
        await self._cleanup(mcp_client, "mkdir_test_newdir")

    @pytest.mark.asyncio
    async def test_delete_file(self, mcp_client):
        """Test file deletion."""
        await self._cleanup(mcp_client, "delete_test_to_delete.txt")
        await mcp_client.file_write("delete_test_to_delete.txt", "delete me")
        result = await mcp_client.file_delete("delete_test_to_delete.txt")
        assert result["deleted"] is True
        
        exists = await mcp_client.file_exists("delete_test_to_delete.txt")
        assert exists["exists"] is False

    @pytest.mark.asyncio
    async def test_delete_directory_recursive(self, mcp_client):
        """Test recursive directory deletion."""
        await self._cleanup(mcp_client, "delete_recursive_dir")
        await mcp_client.file_write("delete_recursive_dir/file1.txt", "1")
        await mcp_client.file_write("delete_recursive_dir/file2.txt", "2")
        
        result = await mcp_client.file_delete("delete_recursive_dir", recursive=True)
        assert result["deleted"] is True
        
        exists = await mcp_client.file_exists("delete_recursive_dir")
        assert exists["exists"] is False

    @pytest.mark.asyncio
    async def test_copy_file(self, mcp_client):
        """Test file copy."""
        await self._cleanup(mcp_client, "copy_test_source.txt", "copy_test_dest.txt")
        await mcp_client.file_write("copy_test_source.txt", "original")
        result = await mcp_client.file_copy("copy_test_source.txt", "copy_test_dest.txt")
        assert result["copied"] is True
        
        read_result = await mcp_client.file_read("copy_test_dest.txt")
        assert read_result["content"] == "original"
        await self._cleanup(mcp_client, "copy_test_source.txt", "copy_test_dest.txt")

    @pytest.mark.asyncio
    async def test_move_file(self, mcp_client):
        """Test file move/rename."""
        await self._cleanup(mcp_client, "move_test_original.txt", "move_test_renamed.txt")
        await mcp_client.file_write("move_test_original.txt", "content")
        result = await mcp_client.file_move("move_test_original.txt", "move_test_renamed.txt")
        assert result["moved"] is True
        
        exists_old = await mcp_client.file_exists("move_test_original.txt")
        assert exists_old["exists"] is False
        
        read_result = await mcp_client.file_read("move_test_renamed.txt")
        assert read_result["content"] == "content"
        await self._cleanup(mcp_client, "move_test_renamed.txt")

    @pytest.mark.asyncio
    async def test_exists(self, mcp_client):
        """Test path existence check."""
        await self._cleanup(mcp_client, "exists_test_exists.txt")
        await mcp_client.file_write("exists_test_exists.txt", "here")
        
        result = await mcp_client.file_exists("exists_test_exists.txt")
        assert result["exists"] is True
        assert result["is_file"] is True
        
        result2 = await mcp_client.file_exists("not_exists.txt")
        assert result2["exists"] is False
        await self._cleanup(mcp_client, "exists_test_exists.txt")

    @pytest.mark.asyncio
    async def test_stat(self, mcp_client):
        """Test file statistics."""
        await self._cleanup(mcp_client, "stat_test_stat.txt")
        await mcp_client.file_write("stat_test_stat.txt", "content for stat")
        result = await mcp_client.file_stat("stat_test_stat.txt")
        assert result["name"] == "stat_test_stat.txt"
        assert result["size"] > 0
        assert result["is_file"] is True
        assert result["extension"] == ".txt"
        await self._cleanup(mcp_client, "stat_test_stat.txt")

    @pytest.mark.asyncio
    async def test_path_traversal_blocked(self, mcp_client):
        """Test that path traversal is blocked."""
        with pytest.raises(MCPToolError):
            await mcp_client.file_read("../outside.txt")
        
        with pytest.raises(MCPToolError):
            await mcp_client.file_write("../../etc/passwd", "hack")


class TestVectorDBServer:
    """Tests for Vector Database MCP Server."""

    async def _cleanup_collection(self, mcp_client, collection):
        """Clean up test collection."""
        try:
            await mcp_client.vector_delete_collection(collection)
        except Exception:
            pass

    @pytest.mark.asyncio
    async def test_store_and_retrieve(self, mcp_client):
        """Test storing and retrieving documents."""
        collection = "test_store_retrieve"
        await self._cleanup_collection(mcp_client, collection)
        documents = [
            "The quick brown fox jumps over the lazy dog",
            "Machine learning is a subset of artificial intelligence",
            "Python is a popular programming language"
        ]
        
        # Store
        store_result = await mcp_client.vector_store(collection, documents)
        assert store_result["stored"] == 3
        assert len(store_result["ids"]) == 3
        
        # Retrieve
        retrieve_result = await mcp_client.vector_retrieve(collection, "programming language", k=2)
        assert retrieve_result["count"] <= 2
        assert len(retrieve_result["results"]) <= 2
        
        # Check relevance - Python doc should be most relevant
        if retrieve_result["results"]:
            top = retrieve_result["results"][0]
            assert "Python" in top["content"]
        await self._cleanup_collection(mcp_client, collection)

    @pytest.mark.asyncio
    async def test_store_with_metadata(self, mcp_client):
        """Test storing with metadata and IDs."""
        collection = "test_meta"
        await self._cleanup_collection(mcp_client, collection)
        documents = ["Doc 1", "Doc 2"]
        metadatas = [{"category": "A"}, {"category": "B"}]
        ids = ["id1", "id2"]
        
        store_result = await mcp_client.vector_store(
            collection, documents, metadatas=metadatas, ids=ids
        )
        assert store_result["ids"] == ids
        
        # Get by IDs
        get_result = await mcp_client.vector_get(collection, ["id1"])
        assert get_result["count"] == 1
        assert get_result["documents"][0]["metadata"]["category"] == "A"
        await self._cleanup_collection(mcp_client, collection)

    @pytest.mark.asyncio
    async def test_retrieve_with_filter(self, mcp_client):
        """Test retrieval with metadata filter."""
        collection = "test_filter"
        await self._cleanup_collection(mcp_client, collection)
        documents = ["Apple fruit", "Apple company", "Orange fruit"]
        metadatas = [
            {"type": "fruit", "name": "apple"},
            {"type": "company", "name": "apple"},
            {"type": "fruit", "name": "orange"}
        ]
        
        await mcp_client.vector_store(collection, documents, metadatas=metadatas)
        
        # Filter for fruit only
        result = await mcp_client.vector_retrieve(
            collection, "apple", k=5, filter={"type": "fruit"}
        )
        # Should only return fruit results
        for r in result["results"]:
            assert r["metadata"]["type"] == "fruit"
        await self._cleanup_collection(mcp_client, collection)

    @pytest.mark.asyncio
    async def test_get_documents(self, mcp_client):
        """Test getting documents by IDs."""
        collection = "test_get"
        await self._cleanup_collection(mcp_client, collection)
        documents = ["Content 1", "Content 2"]
        ids = ["doc1", "doc2"]
        
        await mcp_client.vector_store(collection, documents, ids=ids)
        result = await mcp_client.vector_get(collection, ["doc1", "doc2"])
        assert result["count"] == 2
        await self._cleanup_collection(mcp_client, collection)

    @pytest.mark.asyncio
    async def test_delete_documents(self, mcp_client):
        """Test document deletion."""
        collection = "test_delete"
        await self._cleanup_collection(mcp_client, collection)
        documents = ["To delete", "To keep"]
        ids = ["del1", "keep1"]
        
        await mcp_client.vector_store(collection, documents, ids=ids)
        
        # Delete one
        delete_result = await mcp_client.vector_delete(collection, ids=["del1"])
        assert delete_result["deleted"] == 1
        
        # Verify
        get_result = await mcp_client.vector_get(collection, ["del1", "keep1"])
        assert get_result["count"] == 1
        assert get_result["documents"][0]["id"] == "keep1"
        await self._cleanup_collection(mcp_client, collection)

    @pytest.mark.asyncio
    async def test_count(self, mcp_client):
        """Test document count."""
        collection = "test_count"
        await self._cleanup_collection(mcp_client, collection)
        documents = ["A", "B", "C"]
        
        await mcp_client.vector_store(collection, documents)
        result = await mcp_client.vector_count(collection)
        assert result["count"] == 3
        await self._cleanup_collection(mcp_client, collection)

    @pytest.mark.asyncio
    async def test_list_collections(self, mcp_client):
        """Test listing collections."""
        result = await mcp_client.vector_list_collections()
        assert "collections" in result
        assert "total" in result
        # Should have our test collections
        names = [c["name"] for c in result["collections"]]
        # At least the collections we created in other tests should exist

    @pytest.mark.asyncio
    async def test_create_delete_collection(self, mcp_client):
        """Test collection creation and deletion."""
        collection = "test_create_delete"
        await self._cleanup_collection(mcp_client, collection)
        # Create
        create_result = await mcp_client.vector_create_collection(collection)
        assert create_result["created"] is True
        
        # Verify it exists
        list_result = await mcp_client.vector_list_collections()
        names = [c["name"] for c in list_result["collections"]]
        assert collection in names
        
        # Delete
        delete_result = await mcp_client.vector_delete_collection(collection)
        assert delete_result["deleted"] is True
        
        # Verify it's gone
        list_result2 = await mcp_client.vector_list_collections()
        names2 = [c["name"] for c in list_result2["collections"]]
        assert collection not in names2


class TestAgentMCPClientIntegration:
    """Integration tests for AgentMCPClient wrapper."""

    @pytest.mark.asyncio
    async def test_client_creation(self):
        """Test client creation with custom servers."""
        servers = [
            ClientServerConfig(name="web_search", port=8101),
            ClientServerConfig(name="calculator", port=8102),
        ]
        client = AgentMCPClient(servers=servers)
        assert "web_search" in client.servers
        assert "calculator" in client.servers
        await client.close()

    @pytest.mark.asyncio
    async def test_context_manager(self, mcp_servers):
        """Test client as async context manager."""
        servers = [ClientServerConfig(name="calculator", port=8102)]
        async with AgentMCPClient(servers=servers) as client:
            result = await client.calculate("1 + 1")
            assert result["result"] == 2

    @pytest.mark.asyncio
    async def test_health_check_all(self, mcp_client):
        """Test health check for all servers."""
        results = await mcp_client.check_all_servers()
        assert "calculator" in results
        assert "file_ops" in results
        assert "vector_db" in results
        # All should be healthy in test environment
        for name, result in results.items():
            assert result["healthy"] is True, f"{name} not healthy: {result}"

    @pytest.mark.asyncio
    async def test_list_tools_all(self, mcp_client):
        """Test listing tools for all servers."""
        for server_name in ["web_search", "calculator", "file_ops", "vector_db"]:
            tools = await mcp_client.list_tools(server_name)
            assert isinstance(tools, list)
            assert len(tools) > 0

    @pytest.mark.asyncio
    async def test_cross_server_workflow(self, mcp_client):
        """Test workflow using multiple servers."""
        # 1. Calculate financial metrics
        ue = await mcp_client.unit_economics(
            revenue_per_unit=50,
            variable_cost_per_unit=20,
            fixed_costs=10000,
            units_sold=500
        )
        assert ue["unit_economics"]["net_profit"] == 5000  # (50-20)*500 - 10000
        
        # 2. Store results in vector DB
        await mcp_client.vector_store(
            "financial_analysis",
            [json.dumps(ue)]
        )
        
        # 3. Retrieve analysis
        retrieve = await mcp_client.vector_retrieve("financial_analysis", "unit economics")
        assert retrieve["count"] >= 1
        
        # 4. Write report to file
        report = f"Unit Economics Analysis: Net Profit = ${ue['unit_economics']['net_profit']}"
        await mcp_client.file_write("reports/analysis.txt", report)
        
        # 5. Read back
        read_back = await mcp_client.file_read("reports/analysis.txt")
        assert "5000" in read_back["content"]

    @pytest.mark.asyncio
    async def test_error_handling_connection(self):
        """Test connection error handling."""
        servers = [ClientServerConfig(name="calculator", port=9999)]  # Non-existent port
        client = AgentMCPClient(servers=servers, timeout=1.0)
        
        with pytest.raises(MCPConnectionError):
            await client.calculate("1 + 1")
        
        await client.close()

    @pytest.mark.asyncio
    async def test_error_handling_tool_not_found(self, mcp_client):
        """Test tool not found error."""
        # Direct JSON-RPC call to non-existent tool
        json_client = JSONRPCClient("http://localhost:8102")
        with pytest.raises(MCPToolError):
            await json_client.call_tool("non_existent_tool", {})
        await json_client.close()


class TestLauncherIntegration:
    """Tests for MCP Launcher integration."""

    @pytest.mark.asyncio
    async def test_launcher_config(self):
        """Test launcher configuration loading."""
        from mcp_servers import MCPLauncher
        launcher = MCPLauncher()
        assert "web_search" in launcher.servers
        assert "calculator" in launcher.servers
        assert "file_ops" in launcher.servers
        assert "vector_db" in launcher.servers
        
        # Check default ports
        assert launcher.servers["web_search"].port == 8101
        assert launcher.servers["calculator"].port == 8102
        assert launcher.servers["file_ops"].port == 8103
        assert launcher.servers["vector_db"].port == 8104

    @pytest.mark.asyncio
    async def test_get_server_url(self):
        """Test getting server URLs."""
        from mcp_servers import MCPLauncher
        launcher = MCPLauncher()
        url = launcher.get_server_url("calculator")
        assert url == "http://localhost:8102"

    @pytest.mark.asyncio
    async def test_status_check(self, mcp_servers):
        """Test server status checking."""
        from mcp_servers import MCPLauncher
        launcher = MCPLauncher()
        status = launcher.status()
        assert "web_search" in status
        assert "calculator" in status
        assert status["calculator"]["port"] == 8102


class TestJSONRPCClient:
    """Tests for low-level JSONRPCClient."""

    @pytest.mark.asyncio
    async def test_direct_jsonrpc_call(self, mcp_servers):
        """Test direct JSON-RPC call."""
        client = JSONRPCClient("http://localhost:8102")
        
        # Initialize
        init_result = await client.initialize()
        assert init_result["serverInfo"]["name"] == "calculator"
        
        # List tools
        tools = await client.list_tools()
        tool_names = [t["name"] for t in tools]
        assert "calculate" in tool_names
        
        # Call tool
        result = await client.call_tool("calculate", {"expression": "5 * 5"})
        assert result["result"] == 25
        
        await client.close()

    @pytest.mark.asyncio
    async def test_health_check(self, mcp_servers):
        """Test health check endpoint."""
        client = JSONRPCClient("http://localhost:8102")
        health = await client.health_check()
        assert health["status"] == "healthy"
        assert health["server"] == "calculator"
        await client.close()

    @pytest.mark.asyncio
    async def test_capabilities(self, mcp_servers):
        """Test capabilities endpoint."""
        client = JSONRPCClient("http://localhost:8102")
        caps = await client.get_capabilities()
        assert "tools" in caps
        assert "resources" in caps
        assert "prompts" in caps
        await client.close()


# --- Run Tests ---

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])