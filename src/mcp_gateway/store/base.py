"""Abstract store interface for MCP server configurations."""

from abc import ABC, abstractmethod
from typing import Optional

from ..models import MCPServerConfig


class AbstractStore(ABC):
    """Abstract interface for persistent configuration storage."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the store (create tables, etc.)."""
        ...

    @abstractmethod
    async def save(self, config: MCPServerConfig) -> None:
        """Save or update a server configuration."""
        ...

    @abstractmethod
    async def get(self, server_id: str) -> Optional[MCPServerConfig]:
        """Get a single server configuration by ID."""
        ...

    @abstractmethod
    async def get_all(self) -> list[MCPServerConfig]:
        """Get all server configurations."""
        ...

    @abstractmethod
    async def delete(self, server_id: str) -> bool:
        """Delete a server configuration. Returns True if deleted."""
        ...

    @abstractmethod
    async def set_enabled(self, server_id: str, enabled: bool) -> bool:
        """Enable or disable a server. Returns True if updated."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the store connection."""
        ...
