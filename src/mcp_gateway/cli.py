"""CLI entry point for MCP Gateway (Typer)."""

import asyncio
import json
import sys
from typing import Optional

import httpx
import typer

from .models import MCPServerConfig, GatewayConfig, TransportType, StdioTransportConfig, HttpTransportConfig
from .core.gateway import GatewayServer
from .store import SQLiteStore
from .management.manager import ManagementAPI
from .core.proxy import ProxyManager
from .core.registry import ServerRegistry

app = typer.Typer(
    name="mcp-hub",
    help="MCP Hub - Aggregate multiple MCP servers into one unified interface",
)

# Global state for CLI management commands
_store = None
_registry = None
_proxy_manager = None
_management_api = None
_gateway_config = None
_management_port = 9000


def _get_store_path() -> str:
    return _gateway_config.store_path if _gateway_config else "gateway_config.db"


async def _init_management(management_port: int = 9000):
    global _store, _registry, _proxy_manager, _management_api, _management_port
    _management_port = management_port

    store_path = _get_store_path()
    _store = SQLiteStore(store_path)
    await _store.initialize()

    _registry = ServerRegistry()

    # Create a dummy FastMCP for CLI-only operations
    from fastmcp import FastMCP
    dummy = FastMCP(name="cli-only")
    _proxy_manager = ProxyManager(dummy, _registry)
    _management_api = ManagementAPI(_store, _proxy_manager, _registry)


def _run_async(coro):
    """Helper to run async from sync CLI context."""
    return asyncio.get_event_loop().run_until_complete(coro)


async def _notify_gateway_reload(management_port: int = 0) -> bool:
    """Notify the running gateway to reload its configuration.

    Called automatically after CLI operations that modify server configs.
    If the gateway is not running, the request will fail silently.
    """
    port = management_port or _management_port
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(f"http://127.0.0.1:{port}/api/v1/gateway/reload")
            return resp.status_code == 200
    except Exception:
        return False


def _reload(management_port: int = 0):
    """Sync wrapper for auto-reload notification."""
    try:
        return _run_async(_notify_gateway_reload(management_port))
    except Exception:
        return False


@app.command()
def serve(
    transport: str = typer.Option("stdio", "--transport", "-t", help="Transport type: stdio or http"),
    host: str = typer.Option("127.0.0.1", "--host", help="HTTP host"),
    port: int = typer.Option(8000, "--port", "-p", help="HTTP port"),
    path: str = typer.Option("/mcp", "--path", help="HTTP path"),
    management_port: int = typer.Option(9000, "--management-port", help="Management API port"),
    no_management: bool = typer.Option(False, "--no-management", help="Disable management API"),
    store_path: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
    name: str = typer.Option("MCP Gateway", "--name", help="Gateway name"),
    log_level: str = typer.Option("INFO", "--log-level", help="Log level"),
):
    """Start the MCP Gateway server."""
    config = GatewayConfig(
        name=name,
        transport=TransportType.STDIO if transport == "stdio" else TransportType.STREAMABLE_HTTP,
        http_host=host,
        http_port=port,
        http_path=path,
        management_port=management_port,
        management_enabled=not no_management,
        store_path=store_path,
        log_level=log_level,
    )

    global _gateway_config
    _gateway_config = config

    gateway = GatewayServer(config)
    gateway.run()


@app.command()
def register(
    server_id: str = typer.Option(..., "--server-id", help="Unique server identifier"),
    display_name: str = typer.Option("", "--display-name", help="Human-readable name"),
    transport: str = typer.Option("stdio", "--transport", help="Transport type: stdio or http"),
    command: str = typer.Option("", "--command", help="Command for stdio transport"),
    args: str = typer.Option("", "--args", help="Comma-separated arguments for stdio"),
    url: str = typer.Option("", "--url", help="URL for HTTP transport"),
    no_auto_discover: bool = typer.Option(False, "--no-auto-discover", help="Don't connect immediately"),
    tags: str = typer.Option("", "--tags", help="Comma-separated tags"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
    management_port: int = typer.Option(9000, "--management-port", help="Management API port for auto-reload"),
):
    """Register a new downstream MCP server."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    _run_async(_init_management(management_port))

    parts = [a.strip() for a in args.split(",") if a.strip()] if args else []
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    if transport == "stdio":
        stdio_config = StdioTransportConfig(command=command, args=parts)
        http_config = None
    else:
        stdio_config = None
        http_config = HttpTransportConfig(url=url)

    config = MCPServerConfig(
        server_id=server_id,
        display_name=display_name,
        transport=TransportType.STDIO if transport == "stdio" else TransportType.STREAMABLE_HTTP,
        stdio_config=stdio_config,
        http_config=http_config,
        auto_discover=not no_auto_discover,
        tags=tag_list,
    )

    result = _run_async(_management_api.register_server(config))
    typer.echo(f"Registered server: {result.server_id}")
    typer.echo(f"  Transport: {result.transport.value}")
    typer.echo(f"  Auto-discover: {result.auto_discover}")

    if _reload(management_port):
        typer.echo("  Gateway reloaded (changes applied immediately)")


@app.command()
def list(
    status: bool = typer.Option(False, "--status", help="Show connection status"),
    tools: bool = typer.Option(False, "--tools", help="List tools for each server"),
    json_output: bool = typer.Option(False, "--json", help="Output as JSON"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
):
    """List all registered servers."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    _run_async(_init_management())
    servers = _run_async(_management_api.list_servers())

    if json_output:
        typer.echo(json.dumps(servers, indent=2, ensure_ascii=False))
        return

    if not servers:
        typer.echo("No servers registered.")
        typer.echo("Use 'mcp-gateway register --help' to add a server.")
        return

    for s in servers:
        if status:
            icon = "+" if s["connected"] else "-"
            typer.echo(f"  [{icon}] {s['server_id']} ({s['transport']}) enabled={s['enabled']} tools={s['tool_count']}")
        else:
            typer.echo(f"  {s['server_id']} ({s['transport']}) enabled={s['enabled']}")

        if tools and s["tools"]:
            for tool_name in s["tools"]:
                typer.echo(f"    - {s['server_id']}__{tool_name}")


@app.command()
def enable(
    server_id: str = typer.Argument(..., help="Server ID to enable"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
    management_port: int = typer.Option(9000, "--management-port", help="Management API port for auto-reload"),
):
    """Enable a server."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    _run_async(_init_management(management_port))
    success = _run_async(_management_api.enable_server(server_id))
    if success:
        typer.echo(f"Enabled server: {server_id}")
        if _reload(management_port):
            typer.echo("  Gateway reloaded (changes applied immediately)")
    else:
        typer.echo(f"Server not found: {server_id}", err=True)
        raise typer.Exit(code=1)


@app.command()
def disable(
    server_id: str = typer.Argument(..., help="Server ID to disable"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
    management_port: int = typer.Option(9000, "--management-port", help="Management API port for auto-reload"),
):
    """Disable a server."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    _run_async(_init_management(management_port))
    success = _run_async(_management_api.disable_server(server_id))
    if success:
        typer.echo(f"Disabled server: {server_id}")
        if _reload(management_port):
            typer.echo("  Gateway reloaded (changes applied immediately)")
    else:
        typer.echo(f"Server not found: {server_id}", err=True)
        raise typer.Exit(code=1)


@app.command()
def remove(
    server_id: str = typer.Argument(..., help="Server ID to remove"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
    management_port: int = typer.Option(9000, "--management-port", help="Management API port for auto-reload"),
):
    """Remove a server permanently."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    if not force:
        confirm = typer.confirm(f"Remove server '{server_id}'?")
        if not confirm:
            typer.echo("Cancelled.")
            raise typer.Exit(0)

    _run_async(_init_management(management_port))
    success = _run_async(_management_api.remove_server(server_id))
    if success:
        typer.echo(f"Removed server: {server_id}")
        if _reload(management_port):
            typer.echo("  Gateway reloaded (changes applied immediately)")
    else:
        typer.echo(f"Server not found: {server_id}", err=True)
        raise typer.Exit(code=1)


@app.command()
def health(
    server_id: str = typer.Argument(..., help="Server ID"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
):
    """Check health of a server."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    _run_async(_init_management())
    result = _run_async(_management_api.health_check(server_id))
    if "error" in result:
        typer.echo(json.dumps(result, indent=2))
        raise typer.Exit(code=1)

    icon = "+" if result["connected"] else "-"
    typer.echo(f"  [{icon}] {result['server_id']} connected={result['connected']} tools={result['tool_count']}")
    if result.get("error_message"):
        typer.echo(f"  Error: {result['error_message']}")


@app.command()
def reload(
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
):
    """Reload configurations from store (for use with running gateway)."""
    typer.echo("To reload a running gateway, use the management API:")
    typer.echo(f"  curl -X POST http://localhost:9000/api/v1/gateway/reload")
    typer.echo("")
    typer.echo("Or restart the gateway with:")
    typer.echo("  mcp-gateway serve")


@app.command()
def export_config(
    output: str = typer.Option("", "--output", "-o", help="Output file path"),
    json_fmt: bool = typer.Option(True, "--json/--no-json", help="Output as JSON"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
):
    """Export current server configurations."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    _run_async(_init_management())
    result = _run_async(_management_api.export_configs())
    text = json.dumps(result, indent=2, ensure_ascii=False)

    if output:
        with open(output, "w", encoding="utf-8") as f:
            f.write(text)
        typer.echo(f"Exported to {output}")
    else:
        typer.echo(text)


@app.command()
def import_config(
    file: str = typer.Argument(..., help="JSON/YAML config file path"),
    store: str = typer.Option("gateway_config.db", "--store", help="SQLite store path"),
    management_port: int = typer.Option(9000, "--management-port", help="Management API port for auto-reload"),
):
    """Import server configurations from a JSON config file."""
    global _gateway_config
    _gateway_config = GatewayConfig(store_path=store)

    with open(file, "r", encoding="utf-8") as f:
        data = json.load(f)

    _run_async(_init_management(management_port))
    results = _run_async(_management_api.import_configs(data))
    typer.echo(f"Imported {len(results)} servers: {[r.server_id for r in results]}")

    if _reload(management_port):
        typer.echo("  Gateway reloaded (changes applied immediately)")


def main():
    """Entry point for console_scripts."""
    app()


if __name__ == "__main__":
    main()
