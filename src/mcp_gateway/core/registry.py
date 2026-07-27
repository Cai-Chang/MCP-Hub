"""Runtime server registry tracking connection status."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ServerStatus:
    server_id: str
    enabled: bool = True
    connected: bool = False
    tool_count: int = 0
    tools: list[str] = field(default_factory=list)
    last_health_check: Optional[float] = None
    error_message: Optional[str] = None


class ServerRegistry:
    """Tracks runtime state of all configured servers."""

    def __init__(self):
        self._servers: dict[str, ServerStatus] = {}

    def register(self, server_id: str, enabled: bool = True) -> ServerStatus:
        status = ServerStatus(server_id=server_id, enabled=enabled)
        self._servers[server_id] = status
        return status

    def update(self, server_id: str, **kwargs) -> Optional[ServerStatus]:
        status = self._servers.get(server_id)
        if status:
            for key, value in kwargs.items():
                if hasattr(status, key):
                    setattr(status, key, value)
        return status

    def remove(self, server_id: str):
        self._servers.pop(server_id, None)

    def get(self, server_id: str) -> Optional[ServerStatus]:
        return self._servers.get(server_id)

    def get_all(self) -> list[ServerStatus]:
        return list(self._servers.values())

    def clear(self):
        self._servers.clear()
