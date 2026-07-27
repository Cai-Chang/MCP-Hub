"""Transport configuration models."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class TransportType(str, Enum):
    STDIO = "stdio"
    STREAMABLE_HTTP = "streamable-http"
    SSE = "sse"


class StdioTransportConfig(BaseModel):
    command: str = ""
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: Optional[str] = None


class HttpTransportConfig(BaseModel):
    url: str = ""
    headers: dict[str, str] = Field(default_factory=dict)
    auth_token: Optional[str] = None
