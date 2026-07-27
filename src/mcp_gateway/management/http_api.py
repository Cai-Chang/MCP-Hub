"""HTTP management API for the MCP Gateway (powered by Starlette)."""

import json
import logging
from typing import Optional

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware

from ..models import MCPServerConfig, GatewayConfig
from ..core.gateway import GatewayServer
from .manager import ManagementAPI

logger = logging.getLogger(__name__)


def _require_auth(request: Request, token: Optional[str]):
    if token:
        auth = request.headers.get("Authorization", "")
        expected = f"Bearer {token}"
        if auth != expected:
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return None


async def _json_body(request: Request) -> dict:
    try:
        return await request.json()
    except Exception:
        return {}


def create_management_app(
    api: ManagementAPI,
    config: GatewayConfig,
    gateway: GatewayServer,
) -> Starlette:
    """Create the Starlette management API app."""

    middleware = [Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])]

    async def list_servers(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        servers = await api.list_servers()
        return JSONResponse(servers)

    async def create_server(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        body = await _json_body(request)
        try:
            server_config = MCPServerConfig(**body)
        except Exception as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        result = await api.register_server(server_config)
        return JSONResponse(result.model_dump(), status_code=201)

    async def get_server(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        server_id = request.path_params["server_id"]
        result = await api.get_server(server_id)
        if not result:
            return JSONResponse({"error": "Server not found"}, status_code=404)
        return JSONResponse(result)

    async def update_server(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        server_id = request.path_params["server_id"]
        body = await _json_body(request)
        result = await api.update_server(server_id, body)
        if not result:
            return JSONResponse({"error": "Server not found"}, status_code=404)
        return JSONResponse(result.model_dump())

    async def delete_server(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        server_id = request.path_params["server_id"]
        success = await api.remove_server(server_id)
        if not success:
            return JSONResponse({"error": "Server not found"}, status_code=404)
        return JSONResponse({"deleted": True})

    async def enable_server(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        server_id = request.path_params["server_id"]
        success = await api.enable_server(server_id)
        return JSONResponse({"enabled": success})

    async def disable_server(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        server_id = request.path_params["server_id"]
        success = await api.disable_server(server_id)
        return JSONResponse({"disabled": success})

    async def health_check(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        server_id = request.path_params["server_id"]
        result = await api.health_check(server_id)
        return JSONResponse(result)

    async def list_tools(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        tools = await api.get_all_tools()
        return JSONResponse(tools)

    async def gateway_status(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        servers = await api.list_servers()
        total = len(servers)
        connected = sum(1 for s in servers if s.get("connected"))
        return JSONResponse({
            "name": config.name,
            "transport": config.transport.value,
            "total_servers": total,
            "connected_servers": connected,
            "servers": servers,
        })

    async def reload(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        result = await gateway.reload()
        return JSONResponse(result)

    async def export_config(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        result = await api.export_configs()
        return JSONResponse(result)

    async def import_config(request: Request):
        auth_resp = _require_auth(request, config.management_auth_token)
        if auth_resp:
            return auth_resp
        body = await _json_body(request)
        results = await api.import_configs(body)
        return JSONResponse([r.model_dump() for r in results], status_code=201)

    routes = [
        Route("/api/v1/servers", list_servers, methods=["GET"]),
        Route("/api/v1/servers", create_server, methods=["POST"]),
        Route("/api/v1/servers/{server_id:str}", get_server, methods=["GET"]),
        Route("/api/v1/servers/{server_id:str}", update_server, methods=["PUT"]),
        Route("/api/v1/servers/{server_id:str}", delete_server, methods=["DELETE"]),
        Route("/api/v1/servers/{server_id:str}/enable", enable_server, methods=["POST"]),
        Route("/api/v1/servers/{server_id:str}/disable", disable_server, methods=["POST"]),
        Route("/api/v1/servers/{server_id:str}/health", health_check, methods=["GET"]),
        Route("/api/v1/tools", list_tools, methods=["GET"]),
        Route("/api/v1/gateway/status", gateway_status, methods=["GET"]),
        Route("/api/v1/gateway/reload", reload, methods=["POST"]),
        Route("/api/v1/gateway/export", export_config, methods=["GET"]),
        Route("/api/v1/gateway/import", import_config, methods=["POST"]),
    ]

    return Starlette(debug=False, routes=routes, middleware=middleware)
