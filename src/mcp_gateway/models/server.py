"""Server and gateway configuration models."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from .transport import TransportType, StdioTransportConfig, HttpTransportConfig


class MCPServerConfig(BaseModel):
    """Configuration for a single downstream MCP server."""

    server_id: str = Field(..., description="Unique server identifier")
    display_name: str = ""
    description: str = ""

    enabled: bool = True

    transport: TransportType = TransportType.STDIO
    stdio_config: Optional[StdioTransportConfig] = None
    http_config: Optional[HttpTransportConfig] = None

    tool_prefix: Optional[str] = None
    auto_discover: bool = True
    connect_timeout: float = 10.0
    retry_attempts: int = 3

    tags: list[str] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def model_post_init(self, _context) -> None:
        """Set defaults after model init."""
        now = datetime.utcnow().isoformat()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now


class GatewayConfig(BaseModel):
    """Global gateway configuration."""

    name: str = "MCP Gateway"
    transport: TransportType = TransportType.STDIO
    http_host: str = "127.0.0.1"
    http_port: int = 8000
    http_path: str = "/mcp"

    management_enabled: bool = True
    management_port: int = 9000
    management_host: str = "127.0.0.1"
    management_auth_token: Optional[str] = None

    store_type: str = "sqlite"
    store_path: str = "gateway_config.db"

    auto_reload: bool = False

    log_level: str = "INFO"
