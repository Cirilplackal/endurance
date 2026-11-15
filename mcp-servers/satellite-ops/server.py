"""satellite-ops MCP server over Streamable HTTP.

Placeholder for E1.1: it starts and answers the MCP handshake but exposes no tools.
The five tools in docs/contracts.md section 7 arrive in sprint 3.
"""

import os

from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

SERVER_NAME = "satellite-ops"
DEFAULT_PORT = 8100


def build_server() -> MCPServer:
    """Create the MCP server with its liveness route."""
    server = MCPServer(
        SERVER_NAME,
        instructions="Tools for the simulated ENDURANCE satellite fleet. All data is simulated.",
    )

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
