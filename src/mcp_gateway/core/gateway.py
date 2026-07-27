"""GatewayServer - central orchestrator for the MCP Gateway."""

import asyncio
import logging
import threading
from typing import Optional

import uvicorn
from fastmcp import FastMCP

from ..models import GatewayConfig, TransportType
from ..store import AbstractStore, SQLiteStore
from .proxy import ProxyManager
from .registry import ServerRegistry

logger = logging.getLogger(__name__)


class GatewayServer:
    """Central orchestrator for the MCP Gateway.

    Creates a FastMCP instance, loads server configs, connects to downstream
    MCP servers via ProxyManager, and exposes the unified interface.
    """

    def __init__(self, config: GatewayConfig):
        self.config = config
        self.mcp = FastMCP(name=config.name)
        self.registry = ServerRegistry()
        self.proxy_manager = ProxyManager(self.mcp, self.registry)
        self.store: Optional[AbstractStore] = None
        self._management_task: Optional[asyncio.Task] = None

        # Register gateway introspection tools
        self._register_introspection_tools()

    def _register_introspection_tools(self):
        """Register gateway-level introspection tools."""

        @self.mcp.tool()
        async def gateway__list_servers() -> str:
            """List all configured downstream MCP servers and their status."""
            statuses = self.registry.get_all()
            if not statuses:
                return "No servers configured."

            lines = []
            for s in statuses:
                icon = "+" if s.connected else "-"
                lines.append(f"  [{icon}] {s.server_id} connected={s.connected} tools={s.tool_count}")
                if s.error_message:
                    lines.append(f"      error: {s.error_message}")
            return "Gateway servers:\n" + "\n".join(lines)

        @self.mcp.tool()
        async def gateway__list_all_tools() -> str:
            """List all tools from all connected downstream servers."""
            statuses = self.registry.get_all()
            connected = [s for s in statuses if s.connected]
            if not connected:
                return "No connected servers."

            lines = []
            for s in connected:
                lines.append(f"\n[{s.server_id}] ({s.tool_count} tools)")
                for tool_name in s.tools:
                    lines.append(f"  - {s.server_id}_{tool_name}")
            return "Available tools:" + "\n".join(lines)

    async def start(self) -> None:
        """Initialize store, connect to enabled servers, start management API."""
        logging.basicConfig(
            level=getattr(logging, self.config.log_level.upper(), logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )

        # Initialize store
        if self.config.store_type == "sqlite":
            self.store = SQLiteStore(self.config.store_path)
        else:
            raise ValueError(f"Unknown store type: {self.config.store_type}")

        await self.store.initialize()
        logger.info(f"Store initialized: {self.config.store_type} at {self.config.store_path}")

        # Load and connect to configured servers
        configs = await self.store.get_all()
        logger.info(f"Loaded {len(configs)} server configurations")

        if configs:
            results = await self.proxy_manager.sync_servers(configs)
            connected = sum(1 for v in results.values() if v)
            logger.info(f"Connected to {connected}/{len(configs)} servers")

        # Start management API if enabled
        if self.config.management_enabled:
            from ..management.http_api import create_management_app
            from ..management.manager import ManagementAPI

            management_api = ManagementAPI(self.store, self.proxy_manager, self.registry)
            app = create_management_app(management_api, self.config, self)

            config = uvicorn.Config(
                app,
                host=self.config.management_host,
                port=self.config.management_port,
                log_level=self.config.log_level.lower(),
            )
            server = uvicorn.Server(config)

            async def run_management():
                logger.info(
                    f"Management API starting on http://{self.config.management_host}:{self.config.management_port}"
                )
                await server.serve()

            self._management_task = asyncio.ensure_future(run_management())

        logger.info(f"Gateway '{self.config.name}' started")

    def run(self):
        """Run the gateway with the configured transport."""
        if self.config.transport == TransportType.STDIO:
            asyncio.run(self._run_stdio())
        else:
            asyncio.run(self._run_http())

    async def _run_stdio(self):
        """Run via stdio transport."""
        await self.start()
        await self.mcp.run_stdio_async()

    async def _run_http(self):
        """Run via HTTP transport."""
        await self.start()
        await self.mcp.run_http_async(
            host=self.config.http_host,
            port=self.config.http_port,
            path=self.config.http_path,
        )

    async def shutdown(self):
        """Gracefully shutdown the gateway."""
        logger.info("Shutting down gateway...")
        await self.proxy_manager.shutdown()

        if self._management_task:
            self._management_task.cancel()
            try:
                await self._management_task
            except asyncio.CancelledError:
                pass

        if self.store:
            await self.store.close()

        logger.info("Gateway shutdown complete")

    async def reload(self) -> dict:
        """Reload configurations from store and reconcile servers."""
        if not self.store:
            return {"error": "Store not initialized"}

        configs = await self.store.get_all()
        results = await self.proxy_manager.sync_servers(configs)
        return {"results": results}
