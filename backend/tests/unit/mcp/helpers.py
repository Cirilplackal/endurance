"""Test helpers: a small in-process MCP server, reached without any socket.

The server is a FastMCP app served through httpx's ASGI transport. The helper is a context
manager used inside each test, because an MCP session must open and close in one task.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel

from app.mcp.client import CallRecord

URL = "http://localhost:8100/mcp"


class Echo(BaseModel):
    """Output of the echo tool."""

    text: str


def build_fake_server() -> FastMCP:
    """A server with an echo tool, a tool that fails and a tool that is slow."""
    server = FastMCP("fake")

    @server.tool(description="Echo the text back.")
    async def echo(text: str) -> Echo:
        return Echo(text=text)

    @server.tool(description="Always fails with a clear message.")
    async def fail() -> Echo:
        raise ToolError("the fake tool failed on purpose")

    @server.tool(description="Takes a long time.")
    async def slow() -> Echo:
        await asyncio.sleep(5)
        return Echo(text="late")

    return server


class Recorder:
    """Collects the calls the client records."""

    def __init__(self) -> None:
        self.calls: list[CallRecord] = []

    def __call__(self, record: CallRecord) -> None:
        self.calls.append(record)


Factory = Callable[..., httpx.AsyncClient]


@asynccontextmanager
async def serve(
    server: FastMCP | None = None,
    wrap: Callable[[httpx.AsyncBaseTransport], httpx.AsyncBaseTransport] | None = None,
) -> AsyncIterator[Factory]:
    """Run `server` in-process and yield an HTTP client factory that reaches it.

    `wrap` can put a transport in front of the server, for example to fail some requests.
    """
    app = (server or build_fake_server()).streamable_http_app()
    async with app.router.lifespan_context(app):
        transport: httpx.AsyncBaseTransport = httpx.ASGITransport(app=app)
        if wrap is not None:
            transport = wrap(transport)

        def factory(
            headers: dict[str, str] | None = None,
            timeout: httpx.Timeout | None = None,
            auth: httpx.Auth | None = None,
        ) -> httpx.AsyncClient:
            return httpx.AsyncClient(
                transport=transport, base_url="http://localhost:8100", timeout=timeout
            )

        yield factory
