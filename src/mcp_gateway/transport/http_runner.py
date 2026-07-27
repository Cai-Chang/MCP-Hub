"""HTTP transport runner."""

import asyncio
import logging

from ..core.gateway import GatewayServer

logger = logging.getLogger(__name__)


def run_http(gateway: GatewayServer):
    """Run the gateway via HTTP transport."""
    async def _start():
        await gateway.start()

    asyncio.run(_start())
    gateway.mcp.run(
        transport="http",
        host=gateway.config.http_host,
        port=gateway.config.http_port,
        path=gateway.config.http_path,
    )
