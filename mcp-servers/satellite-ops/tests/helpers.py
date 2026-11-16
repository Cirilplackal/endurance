"""Helpers that open an in-memory MCP client around one call, so no fixture spans tasks."""

from collections.abc import Callable

import httpx
from mcp.client import Client
from mcp_types import CallToolResult, ListToolsResult

from backend_client import BackendClient
from server import build_server

Handler = Callable[[httpx.Request], httpx.Response]


def _refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


def make_client(handler: Handler) -> Client:
    """An in-memory MCP client for a server whose backend is answered by `handler`."""
    transport = httpx.MockTransport(handler)
    return Client(build_server(BackendClient("http://backend.test", transport=transport)))


async def call_tool(
    handler: Handler, name: str, arguments: dict[str, object] | None = None
) -> CallToolResult:
    """Connect, call one tool, disconnect."""
    async with make_client(handler) as client:
        return await client.call_tool(name, arguments or {})


async def list_tools(handler: Handler) -> ListToolsResult:
    """Connect, list the tools, disconnect."""
    async with make_client(handler) as client:
        return await client.list_tools()


backend_down: Handler = _refuse
