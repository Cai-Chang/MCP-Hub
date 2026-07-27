"""Stdio transport runner."""

import asyncio
import logging

from ..core.gateway import GatewayServer

logger = logging.getLogger(__name__)


def run_stdio(gateway: GatewayServer):
    """Run the gateway via stdio transport."""
    async def _start():
        await gateway.start()

    asyncio.run(_start())
    gateway.mcp.run()
