"""
Web Search MCP Server

Provides web search capabilities using SerpAPI (primary) and DuckDuckGo (fallback).
Includes 24-hour caching for search results.
"""

import asyncio
import hashlib
import json
import time
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS

from .base import MCPServer, ToolCallParams


@dataclass
class CacheEntry:
    data: Any
    timestamp: float
    expires_at: float


class SearchCache:
    """In-memory cache with 24-hour TTL."""
    
    def __init__(self, ttl_hours: int = 24):
        self.cache: Dict[str, CacheEntry] = {}
        self.ttl_seconds = ttl_hours * 3600
    
    def _make_key(self, query: str, num_results: int, source: str) -> str:
        key_str = f"{query}:{num_results}:{source}"
        return hashlib.sha256(key_str.encode()).hexdigest()[:32]
    
    def get(self, query: str, num_results: int, source: str) -> Optional[Any]:
        key = self._make_key(query, num_results, source)
        entry = self.cache.get(key)
        if entry and time.time() < entry.expires_at:
            return entry.data
        elif entry:
            del self.cache[key]
        return None
    
    def set(self, query: str, num_results: int, source: str, data: Any):
        key = self._make_key(query, num_results, source)
        now = time.time()
        self.cache[key] = CacheEntry(
            data=data,
            timestamp=now,
            expires_at=now + self.ttl_seconds
        )
    
    def clear_expired(self):
        now = time.time()
        expired_keys = [k for k, v in self.cache.items() if now >= v.expires_at]
        for k in expired_keys:
            del self.cache[k]


class WebSearchServer(MCPServer):
    """MCP Server for web search operations."""
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8101,
        serpapi_key: Optional[str] = None
    ):
        self.serpapi_key = serpapi_key or os.getenv("SERPAPI_KEY")
        self.cache = SearchCache(ttl_hours=24)
        self.http_client = httpx.AsyncClient(timeout=30.0)
        
        super().__init__(
            name="web_search",
            version="1.0.0",
            host=host,
            port=port,
            description="Web search with SerpAPI and DuckDuckGo fallback"
        )
    
    def setup_tools(self):
        """Register web search tools."""
        
        @self.register_tool(
            name="search",
            description="Search the web using SerpAPI (primary) or DuckDuckGo (fallback)",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "num_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
                    "source": {"type": "string", "enum": ["auto", "serpapi", "duckduckgo"], "default": "auto"}
                },
                "required": ["query"]
            }
        )
        async def search(query: str, num_results: int = 10, source: str = "auto") -> List[Dict[str, Any]]:
            return await self._search(query, num_results, source)
        
        @self.register_tool(
            name="fetch",
            description="Fetch and extract content from a URL",
            input_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to fetch"},
                    "extract_text": {"type": "boolean", "default": True}
                },
                "required": ["url"]
            }
        )
        async def fetch(url: str, extract_text: bool = True) -> Dict[str, Any]:
            return await self._fetch(url, extract_text)
        
        @self.register_tool(
            name="extract",
            description="Extract structured data from a URL using a schema",
            input_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to extract from"},
                    "schema": {"type": "object", "description": "JSON schema for extraction"}
                },
                "required": ["url", "schema"]
            }
        )
        async def extract(url: str, schema: Dict[str, Any]) -> Dict[str, Any]:
            return await self._extract(url, schema)
    
    def setup_resources(self):
        """Register resources."""
        
        @self.register_resource(
            uri="web-search://cache/stats",
            name="Cache Statistics",
            description="Current cache statistics",
            mime_type="application/json"
        )
        def cache_stats() -> Dict[str, Any]:
            self.cache.clear_expired()
            return {
                "entries": len(self.cache.cache),
                "ttl_hours": 24
            }
    
    def setup_prompts(self):
        """Register prompts."""
        
        @self.register_prompt(
            name="search_strategy",
            description="Generate a search strategy for a research topic",
            arguments=[
                {"name": "topic", "type": "string", "description": "Research topic"},
                {"name": "depth", "type": "string", "enum": ["shallow", "deep"], "default": "shallow"}
            ]
        )
        def search_strategy(topic: str, depth: str = "shallow") -> List[Dict[str, str]]:
            queries = [
                f"{topic} overview",
                f"{topic} latest developments",
                f"{topic} key players",
            ]
            if depth == "deep":
                queries.extend([
                    f"{topic} technical details",
                    f"{topic} case studies",
                    f"{topic} challenges limitations",
                ])
            return [
                {"role": "user", "content": f"Search for: {q}"} for q in queries
            ]
    
    async def _search(self, query: str, num_results: int, source: str) -> List[Dict[str, Any]]:
        """Perform web search with caching."""
        # Check cache first
        cached = self.cache.get(query, num_results, source)
        if cached is not None:
            return cached
        
        results = []
        
        if source in ("auto", "serpapi") and self.serpapi_key:
            try:
                results = await self._search_serpapi(query, num_results)
                if results:
                    self.cache.set(query, num_results, source, results)
                    return results
            except Exception as e:
                logger.warning(f"SerpAPI search failed: {e}, falling back to DuckDuckGo")
        
        # Fallback to DuckDuckGo
        if source in ("auto", "duckduckgo"):
            results = await self._search_duckduckgo(query, num_results)
            self.cache.set(query, num_results, source, results)
        
        return results
    
    async def _search_serpapi(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using SerpAPI."""
        params = {
            "q": query,
            "num": min(num_results, 20),
            "api_key": self.serpapi_key,
            "engine": "google",
        }
        
        response = await self.http_client.get("https://serpapi.com/search", params=params)
        response.raise_for_status()
        data = response.json()
        
        results = []
        for item in data.get("organic_results", [])[:num_results]:
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
                "source": "serpapi",
                "position": item.get("position", 0)
            })
        
        return results
    
    async def _search_duckduckgo(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using DuckDuckGo."""
        loop = asyncio.get_event_loop()
        
        def _ddg_search():
            with DDGS() as ddgs:
                return list(ddgs.text(query, max_results=num_results))
        
        ddg_results = await loop.run_in_executor(None, _ddg_search)
        
        results = []
        for i, item in enumerate(ddg_results):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("href", ""),
                "snippet": item.get("body", ""),
                "source": "duckduckgo",
                "position": i + 1
            })
        
        return results
    
    async def _fetch(self, url: str, extract_text: bool) -> Dict[str, Any]:
        """Fetch content from a URL."""
        try:
            response = await self.http_client.get(url, follow_redirects=True)
            response.raise_for_status()
            
            content_type = response.headers.get("content-type", "")
            html = response.text
            
            result = {
                "url": url,
                "status_code": response.status_code,
                "content_type": content_type,
                "html": html[:50000] if len(html) > 50000 else html  # Limit size
            }
            
            if extract_text and "text/html" in content_type:
                soup = BeautifulSoup(html, "html.parser")
                # Remove script and style elements
                for script in soup(["script", "style", "noscript"]):
                    script.decompose()
                text = soup.get_text(separator="\n", strip=True)
                result["text"] = text[:10000]  # Limit text size
            
            return result
            
        except Exception as e:
            return {
                "url": url,
                "error": str(e),
                "status_code": getattr(e, "response", {}).status_code if hasattr(e, "response") else None
            }
    
    async def _extract(self, url: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Extract structured data from URL using schema."""
        # Fetch the page
        fetch_result = await self._fetch(url, extract_text=True)
        
        if "error" in fetch_result:
            return {"error": fetch_result["error"], "url": url}
        
        # Simple schema-based extraction using BeautifulSoup
        html = fetch_result.get("html", "")
        soup = BeautifulSoup(html, "html.parser")
        
        extracted = {}
        properties = schema.get("properties", {})
        
        for field_name, field_schema in properties.items():
            field_type = field_schema.get("type", "string")
            selector = field_schema.get("selector")
            attribute = field_schema.get("attribute", "text")
            
            if selector:
                element = soup.select_one(selector)
                if element:
                    if attribute == "text":
                        extracted[field_name] = element.get_text(strip=True)
                    else:
                        extracted[field_name] = element.get(attribute)
                else:
                    extracted[field_name] = None
            else:
                # Try to find by common patterns
                extracted[field_name] = None
        
        return {
            "url": url,
            "extracted": extracted,
            "schema": schema
        }
    
    async def close(self):
        """Close HTTP client."""
        await self.http_client.aclose()


import logging
logger = logging.getLogger(__name__)


# Module-level app for uvicorn module:app startup
web_search_server = WebSearchServer()
app = web_search_server.app