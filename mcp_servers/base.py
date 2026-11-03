"""
Base MCP Server Implementation

Provides JSON-RPC 2.0 transport over HTTP using FastAPI.
Supports tool registration, resource registration, and prompt registration.
"""

import json
import uuid
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Callable, Union
from dataclasses import dataclass, field
from functools import wraps

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn


logger = logging.getLogger(__name__)


# JSON-RPC 2.0 Models
class JSONRPCRequest(BaseModel):
    jsonrpc: str = "2.0"
    method: str
    params: Optional[Dict[str, Any]] = None
    id: Optional[Union[str, int]] = None


class JSONRPCResponse(BaseModel):
    jsonrpc: str = "2.0"
    result: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None
    id: Optional[Union[str, int]] = None


class JSONRPCError(BaseModel):
    code: int
    message: str
    data: Optional[Any] = None


# MCP Protocol Models
class Tool(BaseModel):
    name: str
    description: str
    inputSchema: Dict[str, Any]


class Resource(BaseModel):
    uri: str
    name: str
    description: Optional[str] = None
    mimeType: Optional[str] = None


class Prompt(BaseModel):
    name: str
    description: str
    arguments: Optional[List[Dict[str, Any]]] = None


class ToolCallParams(BaseModel):
    name: str
    arguments: Dict[str, Any]


class ResourceReadParams(BaseModel):
    uri: str


class PromptGetParams(BaseModel):
    name: str
    arguments: Optional[Dict[str, Any]] = None


# Error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
TOOL_NOT_FOUND = -32000
RESOURCE_NOT_FOUND = -32001
PROMPT_NOT_FOUND = -32002


@dataclass
class ToolRegistration:
    name: str
    description: str
    input_schema: Dict[str, Any]
    handler: Callable
    is_async: bool = False


@dataclass
class ResourceRegistration:
    uri: str
    name: str
    description: Optional[str]
    mime_type: Optional[str]
    handler: Callable
    is_async: bool = False


@dataclass
class PromptRegistration:
    name: str
    description: str
    arguments: Optional[List[Dict[str, Any]]]
    handler: Callable
    is_async: bool = False


class MCPServerBase(ABC):
    """
    Base class for MCP (Model Context Protocol) servers.
    
    Implements JSON-RPC 2.0 over HTTP with FastAPI.
    Provides registration for tools, resources, and prompts.
    """
    
    def __init__(
        self,
        name: str,
        version: str = "1.0.0",
        host: str = "localhost",
        port: int = 8000,
        description: str = ""
    ):
        self.name = name
        self.version = version
        self.host = host
        self.port = port
        self.description = description
        
        self.tools: Dict[str, ToolRegistration] = {}
        self.resources: Dict[str, ResourceRegistration] = {}
        self.prompts: Dict[str, PromptRegistration] = {}
        
        self.app = FastAPI(title=f"{name} MCP Server", version=version)
        self._setup_routes()
    
    def _setup_routes(self):
        """Setup FastAPI routes for JSON-RPC endpoint."""
        
        @self.app.post("/")
        async def json_rpc_endpoint(request: Request):
            body = await request.body()
            try:
                rpc_request = JSONRPCRequest.parse_raw(body)
            except Exception as e:
                return self._error_response(None, PARSE_ERROR, f"Parse error: {str(e)}")
            
            return await self._handle_request(rpc_request)
        
        @self.app.get("/health")
        async def health_check():
            return {"status": "healthy", "server": self.name, "version": self.version}
        
        @self.app.get("/capabilities")
        async def capabilities():
            return {
                "tools": [Tool(name=t.name, description=t.description, inputSchema=t.input_schema) 
                         for t in self.tools.values()],
                "resources": [Resource(uri=r.uri, name=r.name, description=r.description, mimeType=r.mime_type)
                             for r in self.resources.values()],
                "prompts": [Prompt(name=p.name, description=p.description, arguments=p.arguments)
                           for p in self.prompts.values()],
            }
    
    async def _handle_request(self, request: JSONRPCRequest) -> JSONResponse:
        """Handle incoming JSON-RPC request."""
        method = request.method
        params = request.params or {}
        request_id = request.id
        
        try:
            if method == "initialize":
                result = await self._handle_initialize(params)
            elif method == "tools/list":
                result = await self._handle_tools_list()
            elif method == "tools/call":
                result = await self._handle_tool_call(params)
            elif method == "resources/list":
                result = await self._handle_resources_list()
            elif method == "resources/read":
                result = await self._handle_resource_read(params)
            elif method == "prompts/list":
                result = await self._handle_prompts_list()
            elif method == "prompts/get":
                result = await self._handle_prompt_get(params)
            else:
                return self._error_response(request_id, METHOD_NOT_FOUND, f"Method not found: {method}")
            
            return self._success_response(request_id, result)
            
        except Exception as e:
            logger.exception(f"Error handling request {method}")
            return self._error_response(request_id, INTERNAL_ERROR, str(e))
    
    async def _handle_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle initialize request."""
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {"listChanged": True},
                "resources": {"subscribe": True, "listChanged": True},
                "prompts": {"listChanged": True},
            },
            "serverInfo": {
                "name": self.name,
                "version": self.version,
            },
        }
    
    async def _handle_tools_list(self) -> Dict[str, Any]:
        """List available tools."""
        return {
            "tools": [
                Tool(name=t.name, description=t.description, inputSchema=t.input_schema)
                for t in self.tools.values()
            ]
        }
    
    async def _handle_tool_call(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Call a tool by name with arguments."""
        tool_params = ToolCallParams(**params)
        tool = self.tools.get(tool_params.name)
        
        if not tool:
            raise ValueError(f"Tool not found: {tool_params.name}")
        
        try:
            if tool.is_async:
                result = await tool.handler(**tool_params.arguments)
            else:
                result = tool.handler(**tool_params.arguments)
            return {"content": [{"type": "text", "text": json.dumps(result, default=str)}]}
        except Exception as e:
            raise ValueError(f"Tool execution failed: {str(e)}")
    
    async def _handle_resources_list(self) -> Dict[str, Any]:
        """List available resources."""
        return {
            "resources": [
                Resource(uri=r.uri, name=r.name, description=r.description, mimeType=r.mime_type)
                for r in self.resources.values()
            ]
        }
    
    async def _handle_resource_read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Read a resource by URI."""
        resource_params = ResourceReadParams(**params)
        resource = self.resources.get(resource_params.uri)
        
        if not resource:
            raise ValueError(f"Resource not found: {resource_params.uri}")
        
        try:
            if resource.is_async:
                content = await resource.handler()
            else:
                content = resource.handler()
            return {
                "contents": [
                    {
                        "uri": resource_params.uri,
                        "mimeType": resource.mime_type or "text/plain",
                        "text": content if isinstance(content, str) else json.dumps(content, default=str)
                    }
                ]
            }
        except Exception as e:
            raise ValueError(f"Resource read failed: {str(e)}")
    
    async def _handle_prompts_list(self) -> Dict[str, Any]:
        """List available prompts."""
        return {
            "prompts": [
                Prompt(name=p.name, description=p.description, arguments=p.arguments)
                for p in self.prompts.values()
            ]
        }
    
    async def _handle_prompt_get(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Get a prompt by name with arguments."""
        prompt_params = PromptGetParams(**params)
        prompt = self.prompts.get(prompt_params.name)
        
        if not prompt:
            raise ValueError(f"Prompt not found: {prompt_params.name}")
        
        try:
            if prompt.is_async:
                messages = await prompt.handler(**(prompt_params.arguments or {}))
            else:
                messages = prompt.handler(**(prompt_params.arguments or {}))
            return {"messages": messages}
        except Exception as e:
            raise ValueError(f"Prompt execution failed: {str(e)}")
    
    def _success_response(self, request_id: Optional[Union[str, int]], result: Any) -> JSONResponse:
        """Create successful JSON-RPC response."""
        return JSONResponse(JSONRPCResponse(id=request_id, result=result).model_dump())
    
    def _error_response(
        self, 
        request_id: Optional[Union[str, int]], 
        code: int, 
        message: str, 
        data: Any = None
    ) -> JSONResponse:
        """Create error JSON-RPC response."""
        error = JSONRPCError(code=code, message=message, data=data)
        return JSONResponse(JSONRPCResponse(id=request_id, error=error.model_dump()).model_dump())
    
    # Registration methods
    def register_tool(
        self,
        name: str,
        description: str,
        input_schema: Dict[str, Any],
        handler: Callable = None
    ):
        """Register a tool with the server."""
        def decorator(func: Callable):
            import inspect
            is_async = inspect.iscoroutinefunction(func)
            self.tools[name] = ToolRegistration(
                name=name,
                description=description,
                input_schema=input_schema,
                handler=func,
                is_async=is_async
            )
            return func
        
        if handler:
            import inspect
            is_async = inspect.iscoroutinefunction(handler)
            self.tools[name] = ToolRegistration(
                name=name,
                description=description,
                input_schema=input_schema,
                handler=handler,
                is_async=is_async
            )
        else:
            return decorator
    
    def register_resource(
        self,
        uri: str,
        name: str,
        description: str = None,
        mime_type: str = None,
        handler: Callable = None
    ):
        """Register a resource with the server."""
        def decorator(func: Callable):
            import inspect
            is_async = inspect.iscoroutinefunction(func)
            self.resources[uri] = ResourceRegistration(
                uri=uri,
                name=name,
                description=description,
                mime_type=mime_type,
                handler=func,
                is_async=is_async
            )
            return func
        
        if handler:
            import inspect
            is_async = inspect.iscoroutinefunction(handler)
            self.resources[uri] = ResourceRegistration(
                uri=uri,
                name=name,
                description=description,
                mime_type=mime_type,
                handler=handler,
                is_async=is_async
            )
        else:
            return decorator
    
    def register_prompt(
        self,
        name: str,
        description: str,
        arguments: List[Dict[str, Any]] = None,
        handler: Callable = None
    ):
        """Register a prompt with the server."""
        def decorator(func: Callable):
            import inspect
            is_async = inspect.iscoroutinefunction(func)
            self.prompts[name] = PromptRegistration(
                name=name,
                description=description,
                arguments=arguments,
                handler=func,
                is_async=is_async
            )
            return func
        
        if handler:
            import inspect
            is_async = inspect.iscoroutinefunction(handler)
            self.prompts[name] = PromptRegistration(
                name=name,
                description=description,
                arguments=arguments,
                handler=handler,
                is_async=is_async
            )
        else:
            return decorator
    
    def run(self):
        """Run the server."""
        uvicorn.run(self.app, host=self.host, port=self.port, log_level="info")
    
    @abstractmethod
    def setup_tools(self):
        """Setup tools - to be implemented by subclasses."""
        pass
    
    @abstractmethod
    def setup_resources(self):
        """Setup resources - to be implemented by subclasses."""
        pass
    
    @abstractmethod
    def setup_prompts(self):
        """Setup prompts - to be implemented by subclasses."""
        pass


class MCPServer(MCPServerBase):
    """
    Concrete MCP Server implementation.
    Subclasses should implement setup_tools, setup_resources, setup_prompts.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_tools()
        self.setup_resources()
        self.setup_prompts()
    
    def setup_tools(self):
        pass
    
    def setup_resources(self):
        pass
    
    def setup_prompts(self):
        pass