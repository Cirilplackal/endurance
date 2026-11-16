"""Client for the satellite-ops MCP server: how the agents reach tools.

Each call opens a short Streamable HTTP session, so there is no connection to keep alive or
repair. A call has a 10 second timeout, one retry if the connection is refused, and typed
errors. Every call is recorded through `record_call`, the single place that will write
`audit_events` rows when that table arrives in Sprint 6.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.interceptors import MCPToolCallRequest
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession

# Re-exported by the SDK at runtime but not marked as public for type checkers.
from mcp.client.streamable_http import (  # type: ignore[attr-defined]
    McpHttpClientFactory,
    create_mcp_http_client,
)
from mcp.client.streamable_http import streamable_http_client as open_streams

logger = logging.getLogger(__name__)

# Seconds one call may take, connecting included.
DEFAULT_TIMEOUT_S = 10.0
# Longest argument summary written to the log, in characters.
SUMMARY_CHARS = 200


class McpError(Exception):
    """Any failure to use the MCP server."""


class McpTimeoutError(McpError):
    """The call did not finish within the timeout."""


class McpConnectionError(McpError):
    """The server could not be reached, even after one retry."""


class McpToolError(McpError):
    """The server was reached and the tool reported an error; the message names the problem."""


@dataclass(frozen=True)
class ToolInfo:
    """A tool as the server describes it, with its JSON schemas."""

    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any] | None


@dataclass(frozen=True)
class ToolResult:
    """What a tool returned: its typed `data` (when it has an output schema) and its text."""

    tool: str
    data: dict[str, Any] | None
    text: str


@dataclass(frozen=True)
class CallRecord:
    """One MCP call, as recorded."""

    tool: str
    arguments: str
    duration_ms: float
    # "ok", "tool_error", "timeout", "connection_error" or "error".
    outcome: str
    attempts: int = 1
    detail: str = ""


def summarize_arguments(arguments: dict[str, Any] | None) -> str:
    """Return the arguments as compact JSON, cut to `SUMMARY_CHARS` characters."""
    text = json.dumps(arguments or {}, separators=(",", ":"), default=str, sort_keys=True)
    return text if len(text) <= SUMMARY_CHARS else text[: SUMMARY_CHARS - 1] + "…"


def record_call(record: CallRecord) -> None:
    """Record one call. Sprint 6 replaces the body with an `audit_events` insert."""
    level = logging.INFO if record.outcome == "ok" else logging.WARNING
    logger.log(
        level,
        "mcp call",
        extra={
            "tool": record.tool,
            "arguments": record.arguments,
            "duration_ms": round(record.duration_ms, 1),
            "outcome": record.outcome,
            "attempts": record.attempts,
            "detail": record.detail,
        },
    )


def _leaves(exc: BaseException) -> list[BaseException]:
    """Flatten exception groups, which anyio task groups wrap errors in."""
    if isinstance(exc, BaseExceptionGroup):
        return [leaf for inner in exc.exceptions for leaf in _leaves(inner)]
    return [exc]


def _is_connection_error(exc: BaseException) -> bool:
    return any(
        isinstance(leaf, httpx.ConnectError | httpx.ConnectTimeout | ConnectionError)
        for leaf in _leaves(exc)
    )


class McpClient:
    """Calls the satellite-ops server at `url`. `http_client_factory` lets tests avoid sockets."""

    def __init__(
        self,
        url: str,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        http_client_factory: McpHttpClientFactory | None = None,
        record: Callable[[CallRecord], None] = record_call,
    ) -> None:
        self._url = url
        self._timeout_s = timeout_s
        self._factory = http_client_factory or create_mcp_http_client
        self._record = record

    @property
    def url(self) -> str:
        """The MCP endpoint this client talks to."""
        return self._url

    async def list_tools(self) -> list[ToolInfo]:
        """Return the server's tools with their input and output schemas."""

        async def operation(session: ClientSession) -> list[ToolInfo]:
            listing = await session.list_tools()
            return [
                ToolInfo(
                    name=tool.name,
                    description=tool.description or "",
                    input_schema=tool.inputSchema,
                    output_schema=tool.outputSchema,
                )
                for tool in listing.tools
            ]

        return await self._run("list_tools", None, operation)

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        """Call tool `name`; a tool-reported error raises `McpToolError` with its message."""

        async def operation(session: ClientSession) -> ToolResult:
            result = await session.call_tool(name, arguments or {})
            text = " ".join(getattr(block, "text", "") for block in result.content).strip()
            if result.isError:
                raise McpToolError(text or f"Tool {name} failed.")
            return ToolResult(tool=name, data=result.structuredContent, text=text)

        return await self._run(name, arguments, operation)

    async def langchain_tools(self) -> list[BaseTool]:
        """Return the server's tools as LangChain tools, ready for an agent to bind.

        Each tool call opens its own session, times out after the same limit, and is recorded.
        A tool error comes back to the agent as text instead of raising, so a small model can
        read it and try again.
        """
        connection: dict[str, Any] = {
            "transport": "streamable_http",
            "url": self._url,
            "timeout": self._timeout_s,
            "sse_read_timeout": self._timeout_s,
            "httpx_client_factory": self._factory,
        }
        return await load_mcp_tools(
            None,
            connection=connection,  # type: ignore[arg-type]
            tool_interceptors=[self._record_interceptor],
        )

    async def _record_interceptor(self, request: MCPToolCallRequest, handler: Any) -> Any:
        """Record a LangChain tool call, then return its result unchanged."""
        started = time.perf_counter()
        outcome, detail = "ok", ""
        try:
            result = await handler(request)
            if getattr(result, "isError", False):
                outcome, detail = "tool_error", "the tool reported an error"
            return result
        except Exception as exc:
            outcome, detail = "error", type(exc).__name__
            raise
        finally:
            self._record(
                CallRecord(
                    tool=request.name,
                    arguments=summarize_arguments(request.args),
                    duration_ms=(time.perf_counter() - started) * 1000,
                    outcome=outcome,
                    detail=detail,
                )
            )

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[ClientSession]:
        timeout = httpx.Timeout(self._timeout_s)
        async with self._factory(None, timeout, None) as http_client:
            async with open_streams(self._url, http_client=http_client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session

    async def _run[T](
        self,
        tool: str,
        arguments: dict[str, Any] | None,
        operation: Callable[[ClientSession], Any],
    ) -> T:
        """Run `operation` in a fresh session: timeout, one connection retry, one record."""
        started = time.perf_counter()
        attempts = 0
        outcome, detail = "ok", ""
        try:
            while True:
                attempts += 1
                try:
                    async with asyncio.timeout(self._timeout_s):
                        async with self._session() as session:
                            result: T = await operation(session)
                            return result
                except TimeoutError as exc:
                    raise McpTimeoutError(
                        f"The MCP server did not answer within {self._timeout_s:g} seconds."
                    ) from exc
                except McpError:
                    raise
                except BaseException as exc:
                    # anyio wraps errors raised inside a session in exception groups.
                    leaves = _leaves(exc)
                    for leaf in leaves:
                        if isinstance(leaf, McpError):
                            raise leaf from exc
                    if any(isinstance(leaf, TimeoutError) for leaf in leaves):
                        raise McpTimeoutError(
                            f"The MCP server did not answer within {self._timeout_s:g} seconds."
                        ) from exc
                    if not _is_connection_error(exc):
                        raise McpError(f"MCP call failed: {_describe(exc)}") from exc
                    if attempts == 1:
                        continue
                    raise McpConnectionError(
                        f"Cannot reach the MCP server at {self._url}. Check that it is running."
                    ) from exc
        except McpTimeoutError as exc:
            outcome, detail = "timeout", str(exc)
            raise
        except McpConnectionError as exc:
            outcome, detail = "connection_error", str(exc)
            raise
        except McpToolError as exc:
            outcome, detail = "tool_error", str(exc)
            raise
        except McpError as exc:
            outcome, detail = "error", str(exc)
            raise
        finally:
            self._record(
                CallRecord(
                    tool=tool,
                    arguments=summarize_arguments(arguments),
                    duration_ms=(time.perf_counter() - started) * 1000,
                    outcome=outcome,
                    attempts=attempts,
                    detail=detail[:SUMMARY_CHARS],
                )
            )


def _describe(exc: BaseException) -> str:
    leaves = _leaves(exc)
    return "; ".join(f"{type(leaf).__name__}: {leaf}" for leaf in leaves)[:SUMMARY_CHARS]
