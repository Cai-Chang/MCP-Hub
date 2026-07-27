"""ManagementAPI - business logic for CRUD operations on server configurations."""

import logging
from typing import Optional

from ..models import MCPServerConfig, GatewayConfig
from ..store import AbstractStore
from ..core.proxy import ProxyManager
from ..core.registry import ServerRegistry

logger = logging.getLogger(__name__)


class ManagementAPI:
    """Provides CRUD operations for managing MCP server configurations.

    Coordinates between the persistent store and the proxy manager.
    """

    def __init__(self, store: AbstractStore, proxy_manager: ProxyManager, registry: ServerRegistry):
        self.store = store
        self.proxy_manager = proxy_manager
        self.registry = registry

    async def register_server(self, config: MCPServerConfig) -> MCPServerConfig:
        """Register a new server and verify connection."""
        await self.store.save(config)
        logger.info(f"Registered server '{config.server_id}'")

        if config.enabled and config.auto_discover:
            success = await self.proxy_manager.connect_server(config)
            if not success:
                logger.warning(f"Server '{config.server_id}' registered but connection failed")
            else:
                # Disconnect after verification — actual connection happens at gateway startup
                await self.proxy_manager.disconnect_server(config.server_id)

        return config

    async def update_server(self, server_id: str, updates: dict) -> Optional[MCPServerConfig]:
        """Update a server configuration and reconnect if needed."""
        existing = await self.store.get(server_id)
        if not existing:
            return None

        # Apply updates
        update_data = existing.model_dump()
        update_data.update(updates)
        new_config = MCPServerConfig(**update_data)

        await self.store.save(new_config)

        # Reconnect if was connected
        if self.proxy_manager.is_mounted(server_id):
            await self.proxy_manager.disconnect_server(server_id)
            if new_config.enabled:
                await self.proxy_manager.connect_server(new_config)

        return new_config

    async def remove_server(self, server_id: str) -> bool:
        """Remove a server: disconnect and delete config."""
        if self.proxy_manager.is_mounted(server_id):
            await self.proxy_manager.disconnect_server(server_id)

        self.registry.remove(server_id)
        return await self.store.delete(server_id)

    async def enable_server(self, server_id: str) -> bool:
        """Enable a server and connect to it."""
        updated = await self.store.set_enabled(server_id, True)
        if not updated:
            return False

        config = await self.store.get(server_id)
        if config:
            return await self.proxy_manager.connect_server(config)
        return False

    async def disable_server(self, server_id: str) -> bool:
        """Disable a server and disconnect it."""
        updated = await self.store.set_enabled(server_id, False)
        if not updated:
            return False

        await self.proxy_manager.disconnect_server(server_id)
        return True

    async def list_servers(self) -> list[dict]:
        """List all servers with their runtime status."""
        configs = await self.store.get_all()
        result = []
        for config in configs:
            status = self.registry.get(config.server_id)
            result.append({
                "server_id": config.server_id,
                "display_name": config.display_name,
                "description": config.description,
                "enabled": config.enabled,
                "transport": config.transport.value,
                "connected": status.connected if status else False,
                "tool_count": status.tool_count if status else 0,
                "tools": status.tools if status else [],
                "error_message": status.error_message if status else None,
                "tags": config.tags,
                "created_at": config.created_at,
                "updated_at": config.updated_at,
            })
        return result

    async def get_server(self, server_id: str) -> Optional[dict]:
        """Get server details with runtime status."""
        config = await self.store.get(server_id)
        if not config:
            return None

        status = self.registry.get(server_id)
        return {
            "server_id": config.server_id,
            "display_name": config.display_name,
            "description": config.description,
            "enabled": config.enabled,
            "transport": config.transport.value,
            "connected": status.connected if status else False,
            "tool_count": status.tool_count if status else 0,
            "tools": status.tools if status else [],
            "error_message": status.error_message if status else None,
            "tags": config.tags,
            "config": config.model_dump(),
            "created_at": config.created_at,
            "updated_at": config.updated_at,
        }

    async def health_check(self, server_id: str) -> dict:
        """Check the health of a specific server."""
        config = await self.store.get(server_id)
        if not config:
            return {"server_id": server_id, "error": "Server not found"}

        status = self.registry.get(server_id)
        return {
            "server_id": server_id,
            "enabled": config.enabled,
            "connected": status.connected if status else False,
            "error_message": status.error_message if status else None,
            "tool_count": status.tool_count if status else 0,
        }

    async def get_all_tools(self) -> dict[str, list[str]]:
        """Get all tools from all connected servers."""
        result = {}
        for status in self.registry.get_all():
            if status.connected:
                result[status.server_id] = status.tools
        return result

    async def export_configs(self) -> dict:
        """Export all configurations as a dict (compatible with MCP config format)."""
        configs = await self.store.get_all()
        mcp_servers = {}
        for config in configs:
            if config.transport.value == "stdio" and config.stdio_config:
                mcp_servers[config.server_id] = {
                    "command": config.stdio_config.command,
                    "args": config.stdio_config.args,
                    "env": config.stdio_config.env or {},
                }
            elif config.http_config:
                mcp_servers[config.server_id] = {
                    "url": config.http_config.url,
                    "transport": config.transport.value,
                }
        return {"mcpServers": mcp_servers}

    async def import_configs(self, data: dict) -> list[MCPServerConfig]:
        """Import configurations from an MCP config dict."""
        results = []
        mcp_servers = data.get("mcpServers", {})
        for server_id, server_config in mcp_servers.items():
            transport = server_config.get("transport", "stdio")
            if transport == "http" or transport == "streamable-http" or transport == "sse":
                config = MCPServerConfig(
                    server_id=server_id,
                    transport=transport,
                    http_config={
                        "url": server_config.get("url", ""),
                        "headers": server_config.get("headers", {}),
                    },
                )
            else:
                config = MCPServerConfig(
                    server_id=server_id,
                    transport="stdio",
                    stdio_config={
                        "command": server_config.get("command", ""),
                        "args": server_config.get("args", []),
                        "env": server_config.get("env", {}),
                    },
                )
            await self.register_server(config)
            results.append(config)
        return results
