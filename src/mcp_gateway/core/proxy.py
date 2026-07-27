"""ProxyManager - manages downstream MCP server connections and mounts them on the gateway."""

import logging
from typing import Optional

from fastmcp import FastMCP, Client
from fastmcp.client.transports import StdioTransport, StreamableHttpTransport
from fastmcp.server import create_proxy

from ..models import MCPServerConfig, TransportType
from .registry import ServerRegistry

logger = logging.getLogger(__name__)


class ProxyManager:
    """Manages lifecycle of downstream MCP server proxy connections."""

    def __init__(self, mcp: FastMCP, registry: ServerRegistry):
        self.mcp = mcp
        self.registry = registry
        self._mounted: dict[str, FastMCP] = {}
        self._clients: dict[str, Client] = {}

    async def connect_server(self, config: MCPServerConfig) -> bool:
        """Connect to a downstream MCP server and mount it on the gateway."""
        server_id = config.server_id
        self.registry.register(server_id, enabled=config.enabled)

        if not config.enabled:
            self.registry.update(server_id, connected=False, error_message="Server is disabled")
            return False

        try:
            prefix = config.tool_prefix or server_id

            # Build transport
            if config.transport == TransportType.STDIO:
                if not config.stdio_config:
                    raise ValueError("stdio transport requires stdio_config")
                transport = StdioTransport(
                    command=config.stdio_config.command,
                    args=config.stdio_config.args,
                    env=config.stdio_config.env or None,
                    cwd=config.stdio_config.cwd or None,
                )
            elif config.transport in (TransportType.STREAMABLE_HTTP, TransportType.SSE):
                if not config.http_config:
                    raise ValueError("HTTP transport requires http_config")
                transport = StreamableHttpTransport(
                    url=config.http_config.url,
                    headers=config.http_config.headers or None,
                )
            else:
                raise ValueError(f"Unsupported transport type: {config.transport}")

            # Create client and initialize (keep alive for proxy lifetime)
            client = Client(transport, timeout=config.connect_timeout)
            await client.__aenter__()

            # Create proxy from client and mount on gateway with prefix
            proxy = create_proxy(client)
            self.mcp.mount(proxy, namespace=prefix)

            self._mounted[server_id] = proxy
            self._clients[server_id] = client

            # Discover tools from the proxy and update registry
            try:
                proxy_tools = await proxy.list_tools()
                tool_names = [t.name for t in proxy_tools]
                self.registry.update(
                    server_id,
                    connected=True,
                    tool_count=len(tool_names),
                    tools=tool_names,
                    error_message=None,
                )
            except Exception:
                self.registry.update(server_id, connected=True, error_message=None)

            logger.info(f"Connected to server '{server_id}' (prefix: {prefix}), {len(self.registry.get(server_id).tools)} tools")
            return True

        except Exception as e:
            self.registry.update(server_id, connected=False, error_message=str(e))
            logger.error(f"Failed to connect to server '{server_id}': {e}")
            return False

    async def disconnect_server(self, server_id: str) -> bool:
        """Disconnect a downstream server (close client, update registry).

        Note: FastMCP does not support unmounting. Use gateway restart
        for a clean state. The disconnected server's tools will be skipped.
        """
        try:
            if server_id in self._clients:
                client = self._clients.pop(server_id)
                try:
                    await client.__aexit__(None, None, None)
                except Exception:
                    pass
            self._mounted.pop(server_id, None)
            self.registry.update(server_id, connected=False, error_message=None)
            logger.info(f"Disconnected server '{server_id}'")
            return True
        except Exception as e:
            logger.error(f"Error disconnecting server '{server_id}': {e}")
            return False

    async def sync_servers(self, configs: list[MCPServerConfig]) -> dict[str, bool]:
        """Reconcile current state with desired configuration.

        Connects new/enabled servers, disconnects removed/disabled ones.
        Returns a dict of server_id -> success.
        """
        config_ids = {c.server_id for c in configs}
        mounted_ids = set(self._mounted.keys())

        results = {}

        # Disconnect servers not in config
        for server_id in mounted_ids - config_ids:
            results[server_id] = await self.disconnect_server(server_id)

        # Connect/update servers from config
        for config in configs:
            if config.enabled:
                if config.server_id in mounted_ids:
                    # Already mounted, skip (could add diff detection later)
                    results[config.server_id] = True
                else:
                    results[config.server_id] = await self.connect_server(config)
            else:
                if config.server_id in mounted_ids:
                    results[config.server_id] = await self.disconnect_server(config.server_id)
                else:
                    results[config.server_id] = True

        return results

    def get_mounted_count(self) -> int:
        return len(self._mounted)

    def is_mounted(self, server_id: str) -> bool:
        return server_id in self._mounted

    async def shutdown(self):
        """Disconnect all servers."""
        for server_id in list(self._mounted.keys()):
            await self.disconnect_server(server_id)
