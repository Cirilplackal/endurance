"""satellite-ops MCP server over Streamable HTTP: five tools over the ENDURANCE backend API.

A thin adapter: it holds no database connection and no simulation code. Every tool calls
the backend through `BackendClient` and returns what the backend said, typed.
"""

import os

from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

from backend_client import BackendClient
from tools import fleet, hotspots, observation, passes

SERVER_NAME = "satellite-ops"
DEFAULT_PORT = 8100
DEFAULT_BACKEND_URL = "http://localhost:8000"


def build_server(backend: BackendClient | None = None) -> MCPServer:
    """Create the MCP server with its five tools; `backend` defaults to BACKEND_URL."""
    backend = backend or BackendClient(os.environ.get("BACKEND_URL", DEFAULT_BACKEND_URL))
    server = MCPServer(
        SERVER_NAME,
        instructions="Tools for the simulated ENDURANCE satellite fleet. All data is simulated.",
    )
    for module in (fleet, hotspots, passes, observation):
        module.register(server, backend)

    # The SDK does not type this decorator, so mypy strict needs the ignore.
    @server.custom_route("/health", methods=["GET"])  # type: ignore[untyped-decorator]
    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return server


def main() -> None:
    """Serve MCP at /mcp on MCP_HOST:MCP_PORT."""
    build_server().run(
        transport="streamable-http",
        host=os.environ.get("MCP_HOST", "127.0.0.1"),
        port=int(os.environ.get("MCP_PORT", DEFAULT_PORT)),
    )


if __name__ == "__main__":
    main()
