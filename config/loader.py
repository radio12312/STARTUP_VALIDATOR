"""Configuration loader for the agent system."""

import os
from pathlib import Path
from typing import Dict, Optional, Any
import yaml
from pydantic import BaseModel

from models.schemas import ProviderConfig, RouterConfig, ProviderName


class FileStoreConfig(BaseModel):
    """File-based store configuration."""
    enabled: bool = True
    base_path: str = "./workspace"
    format: str = "markdown"


class SqliteConfig(BaseModel):
    """SQLite store configuration."""
    enabled: bool = True
    path: str = "./workspace/state.db"


class VectorDBConfig(BaseModel):
    """Vector database configuration."""
    enabled: bool = True
    type: str = "chroma"
    path: str = "./workspace/chroma_db"
    embedding_model: str = "all-MiniLM-L6-v2"


class StateConfig(BaseModel):
    """State management configuration."""
    file_based: FileStoreConfig = FileStoreConfig()
    sqlite: SqliteConfig = SqliteConfig()
    vector_db: VectorDBConfig = VectorDBConfig()


class A2AConfig(BaseModel):
    """A2A Protocol configuration."""
    host: str = "localhost"
    port_range: list[int] = [8000, 8100]
    supervisor_port: int = 8000
    transport: str = "http"
    timeout_seconds: int = 300


class MCPServerConfig(BaseModel):
    """MCP Server configuration."""
    enabled: bool = True
    port: int
    timeout: float = 30.0


class MCPConfig(BaseModel):
    """MCP Server configuration."""
    servers: Dict[str, MCPServerConfig] = {}


class Settings(BaseModel):
    """Application settings loaded from YAML and environment."""
    providers: Dict[ProviderName, ProviderConfig]
    router: RouterConfig
    retry: Dict[str, Any]
    token_tracking: Dict[str, Any]
    logging: Dict[str, Any]
    state: StateConfig = StateConfig()
    a2a: A2AConfig = A2AConfig()
    mcp: MCPConfig = MCPConfig()


def load_config(config_path: Optional[str] = None) -> Settings:
    """Load configuration from YAML file and environment variables."""
    if config_path is None:
        config_path = os.getenv("CONFIG_PATH", "config/settings.yaml")
    
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    
    with open(path, "r") as f:
        config_data = yaml.safe_load(f)
    
    # Override with environment variables
    _apply_env_overrides(config_data)
    
    # Convert provider configs
    providers = {}
    for name, data in config_data.get("providers", {}).items():
        if data.get("enabled", True):
            # Get API key from environment
            env_key_map = {
                "groq": "GROQ_API_KEY",
                "together": "TOGETHER_API_KEY",
                "openrouter": "OPENROUTER_API_KEY",
            }
            if name in env_key_map:
                data["api_key"] = os.getenv(env_key_map[name])
            
            # Get base URL from environment for local
            if name == "local":
                data["base_url"] = os.getenv("OLLAMA_HOST", data.get("base_url"))
                data["model"] = os.getenv("OLLAMA_MODEL", data.get("model"))
            
            providers[ProviderName(name)] = ProviderConfig(**data)
    
    # Create router config
    router_data = config_data.get("router", {})
    router = RouterConfig(
        fallback_chain=[ProviderName(p) for p in router_data.get("fallback_chain", [])],
        routing_rules=router_data.get("routing_rules", {}),
        retry_attempts=config_data.get("retry", {}).get("max_attempts", 3),
        retry_min_wait=config_data.get("retry", {}).get("min_wait", 1.0),
        retry_max_wait=config_data.get("retry", {}).get("max_wait", 10.0),
    )
    
    # Create state config
    state_data = config_data.get("state", {})
    file_store_data = state_data.get("file_based", {})
    sqlite_data = state_data.get("sqlite", {})
    vector_db_data = state_data.get("vector_db", {})
    
    file_store = FileStoreConfig(**file_store_data)
    sqlite = SqliteConfig(**sqlite_data)
    vector_db = VectorDBConfig(**vector_db_data)
    state = StateConfig(file_based=file_store, sqlite=sqlite, vector_db=vector_db)

    # Create A2A config
    a2a_data = config_data.get("a2a", {})
    a2a = A2AConfig(**a2a_data)

    # Create MCP config
    mcp_data = config_data.get("mcp", {})
    servers = {}
    for name, data in mcp_data.get("servers", {}).items():
        servers[name] = MCPServerConfig(**data)
    mcp = MCPConfig(servers=servers)

    return Settings(
        providers=providers,
        router=router,
        retry=config_data.get("retry", {}),
        token_tracking=config_data.get("token_tracking", {}),
        logging=config_data.get("logging", {}),
        state=state,
        a2a=a2a,
        mcp=mcp,
    )


def _apply_env_overrides(config: Dict[str, Any]) -> None:
    """Apply environment variable overrides to config."""
    # Temperature override
    if temp := os.getenv("DEFAULT_TEMPERATURE"):
        for provider in config.get("providers", {}).values():
            provider["temperature"] = float(temp)
    
    # Timeout override
    if timeout := os.getenv("REQUEST_TIMEOUT"):
        for provider in config.get("providers", {}).values():
            provider["timeout"] = int(timeout)
    
    # Retry overrides
    if retries := os.getenv("MAX_RETRIES"):
        config.setdefault("retry", {})["max_attempts"] = int(retries)


def create_router(config_path: Optional[str] = None) -> "ModelRouter":
    """Create a ModelRouter instance from config."""
    from ..models.router import ModelRouter
    
    settings = load_config(config_path)
    return ModelRouter(settings.providers, settings.router)