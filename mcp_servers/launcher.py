"""
MCP Servers Launcher

Launches all MCP servers as background processes.
"""

import asyncio
import subprocess
import sys
import time
import signal
import os
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass

import yaml

# Make config loading optional for testing
try:
    from config.loader import load_settings
except ImportError:
    def load_settings(config_path: str) -> dict:
        """Fallback settings loader for testing."""
        return {"mcp": {"servers": {}}}

from typing import Dict, List, Optional, Any


@dataclass
class ServerConfig:
    name: str
    module: str
    class_name: str
    host: str
    port: int
    enabled: bool = True
    env_vars: Dict[str, str] = None


class MCPLauncher:
    """Manages launching and stopping MCP servers."""
    
    DEFAULT_SERVERS = [
        ServerConfig(
            name="web_search",
            module="mcp_servers.web_search",
            class_name="WebSearchServer",
            host="localhost",
            port=8101,
            env_vars={"SERPAPI_KEY": ""}
        ),
        ServerConfig(
            name="calculator",
            module="mcp_servers.calculator",
            class_name="CalculatorServer",
            host="localhost",
            port=8102
        ),
        ServerConfig(
            name="file_ops",
            module="mcp_servers.file_ops",
            class_name="FileOpsServer",
            host="localhost",
            port=8103
        ),
        ServerConfig(
            name="vector_db",
            module="mcp_servers.vector_db",
            class_name="VectorDBServer",
            host="localhost",
            port=8104
        ),
    ]
    
    def __init__(self, config_path: str = "config/settings.yaml"):
        self.config_path = config_path
        self.settings = load_settings(config_path)
        self.servers: Dict[str, ServerConfig] = {}
        self.processes: Dict[str, subprocess.Popen] = {}
        self._load_config()
    
    def _load_config(self):
        """Load server configuration from settings."""
        mcp_config = self.settings.get("mcp", {})
        servers_config = mcp_config.get("servers", {})
        
        for server in self.DEFAULT_SERVERS:
            server_config = servers_config.get(server.name, {})
            server.enabled = server_config.get("enabled", server.enabled)
            server.port = server_config.get("port", server.port)
            server.host = server_config.get("host", server.host)
            self.servers[server.name] = server
    
    def get_server_url(self, name: str) -> str:
        """Get server URL."""
        server = self.servers.get(name)
        if not server:
            raise ValueError(f"Server not found: {name}")
        return f"http://{server.host}:{server.port}"
    
    def start_server(self, name: str, background: bool = True) -> subprocess.Popen:
        """Start a single MCP server."""
        server = self.servers.get(name)
        if not server:
            raise ValueError(f"Server not found: {name}")
        
        if not server.enabled:
            print(f"Server {name} is disabled, skipping")
            return None
        
        if name in self.processes:
            print(f"Server {name} already running")
            return self.processes[name]
        
        # Build command
        cmd = [
            sys.executable, "-m", "uvicorn",
            f"{server.module}:app",
            "--host", server.host,
            "--port", str(server.port),
            "--log-level", "info"
        ]
        
        # Prepare environment
        env = os.environ.copy()
        if server.env_vars:
            env.update(server.env_vars)
        
        print(f"Starting {name} on {server.host}:{server.port}...")
        
        if background:
            process = subprocess.Popen(
                cmd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            self.processes[name] = process
            
            # Wait a bit for server to start
            time.sleep(2)
            
            # Check if process is still alive
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                print(f"Server {name} failed to start:")
                print(stderr.decode())
                del self.processes[name]
                return None
            
            print(f"Server {name} started (PID: {process.pid})")
            return process
        else:
            # Run in foreground
            return subprocess.run(cmd, env=env)
    
    def start_all(self, background: bool = True) -> Dict[str, subprocess.Popen]:
        """Start all enabled servers."""
        print("Starting MCP servers...")
        print("=" * 50)
        
        for name, server in self.servers.items():
            if server.enabled:
                self.start_server(name, background)
        
        # Wait for all servers to be ready
        if background:
            print("\nWaiting for servers to be ready...")
            self.wait_for_ready()
        
        return self.processes
    
    def stop_server(self, name: str):
        """Stop a single server."""
        if name in self.processes:
            process = self.processes[name]
            print(f"Stopping {name} (PID: {process.pid})...")
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            del self.processes[name]
            print(f"Server {name} stopped")
    
    def stop_all(self):
        """Stop all servers."""
        print("Stopping all MCP servers...")
        print("=" * 50)
        
        for name in list(self.processes.keys()):
            self.stop_server(name)
        
        print("All servers stopped")
    
    def wait_for_ready(self, timeout: int = 30) -> Dict[str, bool]:
        """Wait for all servers to be ready."""
        import httpx
        
        results = {}
        start_time = time.time()
        
        for name, server in self.servers.items():
            if not server.enabled or name not in self.processes:
                results[name] = False
                continue
            
            url = f"http://{server.host}:{server.port}/health"
            ready = False
            
            while time.time() - start_time < timeout:
                try:
                    response = httpx.get(url, timeout=2.0)
                    if response.status_code == 200:
                        ready = True
                        break
                except Exception:
                    pass
                time.sleep(0.5)
            
            results[name] = ready
            status = "✓ Ready" if ready else "✗ Timeout"
            print(f"  {name}: {status}")
        
        return results
    
    def status(self) -> Dict[str, Dict[str, Any]]:
        """Get status of all servers."""
        import httpx
        
        status = {}
        
        for name, server in self.servers.items():
            server_status = {
                "enabled": server.enabled,
                "host": server.host,
                "port": server.port,
                "running": name in self.processes,
                "pid": self.processes[name].pid if name in self.processes else None,
                "healthy": False
            }
            
            if server_status["running"]:
                try:
                    response = httpx.get(
                        f"http://{server.host}:{server.port}/health",
                        timeout=2.0
                    )
                    server_status["healthy"] = response.status_code == 200
                except Exception:
                    pass
            
            status[name] = server_status
        
        return status
    
    def print_status(self):
        """Print server status table."""
        status = self.status()
        
        print("\nMCP Server Status")
        print("=" * 80)
        print(f"{'Name':<20} {'Enabled':<10} {'Running':<10} {'Healthy':<10} {'URL'}")
        print("-" * 80)
        
        for name, info in status.items():
            url = f"http://{info['host']}:{info['port']}"
            print(f"{name:<20} {str(info['enabled']):<10} {str(info['running']):<10} {str(info['healthy']):<10} {url}")
    
    async def run_servers_async(self):
        """Run servers asynchronously (for testing)."""
        import uvicorn
        from mcp_servers.web_search import WebSearchServer
        from mcp_servers.calculator import CalculatorServer
        from mcp_servers.file_ops import FileOpsServer
        from mcp_servers.vector_db import VectorDBServer
        
        servers = []
        
        if self.servers["web_search"].enabled:
            servers.append(WebSearchServer(
                host=self.servers["web_search"].host,
                port=self.servers["web_search"].port
            ))
        
        if self.servers["calculator"].enabled:
            servers.append(CalculatorServer(
                host=self.servers["calculator"].host,
                port=self.servers["calculator"].port
            ))
        
        if self.servers["file_ops"].enabled:
            servers.append(FileOpsServer(
                host=self.servers["file_ops"].host,
                port=self.servers["file_ops"].port
            ))
        
        if self.servers["vector_db"].enabled:
            servers.append(VectorDBServer(
                host=self.servers["vector_db"].host,
                port=self.servers["vector_db"].port
            ))
        
        # Run all servers
        configs = []
        for server in servers:
            config = uvicorn.Config(server.app, host=server.host, port=server.port, log_level="info")
            configs.append(config)
        
        # Create servers
        server_instances = [uvicorn.Server(config) for config in configs]
        
        # Run all
        await asyncio.gather(*[s.serve() for s in server_instances])


def main():
    """Main entry point for launcher."""
    import argparse
    
    parser = argparse.ArgumentParser(description="MCP Servers Launcher")
    parser.add_argument("command", choices=["start", "stop", "restart", "status"], help="Command to execute")
    parser.add_argument("--server", "-s", help="Specific server to start/stop")
    parser.add_argument("--config", "-c", default="config/settings.yaml", help="Config file path")
    parser.add_argument("--foreground", "-f", action="store_true", help="Run in foreground")
    
    args = parser.parse_args()
    
    launcher = MCPLauncher(args.config)
    
    if args.command == "start":
        if args.server:
            launcher.start_server(args.server, background=not args.foreground)
            if not args.foreground:
                # Keep running
                try:
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    launcher.stop_server(args.server)
        else:
            launcher.start_all(background=not args.foreground)
            if not args.foreground:
                try:
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    launcher.stop_all()
    
    elif args.command == "stop":
        if args.server:
            launcher.stop_server(args.server)
        else:
            launcher.stop_all()
    
    elif args.command == "restart":
        if args.server:
            launcher.stop_server(args.server)
            time.sleep(1)
            launcher.start_server(args.server, background=not args.foreground)
        else:
            launcher.stop_all()
            time.sleep(1)
            launcher.start_all(background=not args.foreground)
    
    elif args.command == "status":
        launcher.print_status()


if __name__ == "__main__":
    main()