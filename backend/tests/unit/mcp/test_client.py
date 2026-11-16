"""Unit tests for the MCP client: calls, errors, timeout, retry, recording and LangChain tools."""

import logging

import httpx
import pytest
from langchain_core.tools import BaseTool

from app.mcp.client import (
    SUMMARY_CHARS,
    McpClient,
    McpConnectionError,
    McpError,
    McpTimeoutError,
    McpToolError,
    record_call,
    summarize_arguments,
)
from tests.unit.mcp.helpers import URL, Recorder, serve


class _Flaky(httpx.AsyncBaseTransport):
    """Refuses the first `failures` requests, then passes requests to `inner`."""

    def __init__(self, inner: httpx.AsyncBaseTransport, failures: int) -> None:
        self._inner = inner
        self._failures = failures
        self.requests = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        if self.requests <= self._failures:
            raise httpx.ConnectError("connection refused", request=request)
        return await self._inner.handle_async_request(request)


class _Refusing(httpx.AsyncBaseTransport):
    """Refuses every request and counts them."""

    def __init__(self) -> None:
        self.requests = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        raise httpx.ConnectError("connection refused", request=request)


def _refusing_factory(transport: _Refusing):  # type: ignore[no-untyped-def]
    def factory(headers=None, timeout=None, auth=None):  # type: ignore[no-untyped-def]
        return httpx.AsyncClient(transport=transport, base_url="http://localhost:8100")

    return factory


async def _lc_tools(client: McpClient) -> dict[str, BaseTool]:
    return {tool.name: tool for tool in await client.langchain_tools()}


async def test_list_tools_returns_each_tool_with_its_schemas() -> None:
    async with serve() as factory:
        tools = await McpClient(URL, http_client_factory=factory).list_tools()

    assert [t.name for t in tools] == ["echo", "fail", "slow"]
    echo = tools[0]
    assert echo.description == "Echo the text back."
    assert echo.input_schema["properties"]["text"]["type"] == "string"
    assert echo.output_schema is not None


async def test_call_tool_returns_typed_data_and_text() -> None:
    async with serve() as factory:
        result = await McpClient(URL, http_client_factory=factory).call_tool("echo", {"text": "hi"})

    assert result.tool == "echo"
    assert result.data == {"text": "hi"}
    assert '"hi"' in result.text


async def test_a_tool_reported_error_raises_with_the_tools_message() -> None:
    async with serve() as factory:
        client = McpClient(URL, http_client_factory=factory)
        with pytest.raises(McpToolError, match="the fake tool failed on purpose"):
            await client.call_tool("fail")


async def test_a_call_over_the_timeout_raises_a_typed_timeout_error() -> None:
    recorder = Recorder()
    async with serve() as factory:
        client = McpClient(URL, timeout_s=0.5, http_client_factory=factory, record=recorder)
        with pytest.raises(McpTimeoutError, match="within 0.5 seconds"):
            await client.call_tool("slow")

    assert [(c.tool, c.outcome, c.attempts) for c in recorder.calls] == [("slow", "timeout", 1)]


async def test_a_refused_connection_is_retried_once_and_then_raises() -> None:
    transport = _Refusing()
    recorder = Recorder()
    client = McpClient(URL, http_client_factory=_refusing_factory(transport), record=recorder)

    with pytest.raises(McpConnectionError, match="Cannot reach the MCP server at"):
        await client.call_tool("echo", {"text": "x"})

    assert transport.requests == 2
    assert [(c.outcome, c.attempts) for c in recorder.calls] == [("connection_error", 2)]


async def test_a_call_succeeds_when_the_retry_gets_through() -> None:
    flaky: list[_Flaky] = []

    def wrap(inner: httpx.AsyncBaseTransport) -> httpx.AsyncBaseTransport:
        flaky.append(_Flaky(inner, failures=1))
        return flaky[0]

    recorder = Recorder()
    async with serve(wrap=wrap) as factory:
        client = McpClient(URL, http_client_factory=factory, record=recorder)
        result = await client.call_tool("echo", {"text": "again"})

    assert result.data == {"text": "again"}
    assert [(c.outcome, c.attempts) for c in recorder.calls] == [("ok", 2)]


async def test_a_tool_error_is_not_retried() -> None:
    recorder = Recorder()
    async with serve() as factory:
        client = McpClient(URL, http_client_factory=factory, record=recorder)
        with pytest.raises(McpToolError):
            await client.call_tool("fail")

    assert recorder.calls[0].attempts == 1


async def test_every_call_writes_one_record_with_tool_duration_and_outcome() -> None:
    recorder = Recorder()
    async with serve() as factory:
        client = McpClient(URL, http_client_factory=factory, record=recorder)
        await client.list_tools()
        await client.call_tool("echo", {"text": "hi"})
        with pytest.raises(McpToolError):
            await client.call_tool("fail")

    assert [(c.tool, c.outcome) for c in recorder.calls] == [
        ("list_tools", "ok"),
        ("echo", "ok"),
        ("fail", "tool_error"),
    ]
    assert all(c.duration_ms > 0 for c in recorder.calls)
    assert recorder.calls[1].arguments == '{"text":"hi"}'
    assert "failed on purpose" in recorder.calls[2].detail


def test_record_call_logs_tool_arguments_duration_and_outcome(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from app.mcp.client import CallRecord

    with caplog.at_level(logging.INFO, logger="app.mcp.client"):
        record_call(CallRecord("echo", '{"text":"hi"}', 12.345, "ok"))
        record_call(CallRecord("fail", "{}", 5.0, "tool_error", detail="boom"))

    ok, failed = caplog.records
    assert (ok.levelno, failed.levelno) == (logging.INFO, logging.WARNING)
    assert (ok.tool, ok.arguments, ok.duration_ms, ok.outcome) == (  # type: ignore[attr-defined]
        "echo",
        '{"text":"hi"}',
        12.3,
        "ok",
    )
    assert failed.outcome == "tool_error"  # type: ignore[attr-defined]


def test_argument_summary_is_compact_sorted_and_cut_to_a_limit() -> None:
    assert summarize_arguments({"b": 1, "a": [1, 2]}) == '{"a":[1,2],"b":1}'
    assert summarize_arguments(None) == "{}"
    long = summarize_arguments({"text": "x" * 1000})
    assert len(long) == SUMMARY_CHARS
    assert long.endswith("…")


async def test_langchain_tools_match_the_mcp_tools_and_their_schemas() -> None:
    async with serve() as factory:
        client = McpClient(URL, http_client_factory=factory)
        mcp_tools = {t.name: t for t in await client.list_tools()}
        lc_tools = await client.langchain_tools()

    assert {t.name for t in lc_tools} == set(mcp_tools)
    for tool in lc_tools:
        assert tool.args_schema == mcp_tools[tool.name].input_schema
        assert tool.description == mcp_tools[tool.name].description


async def test_a_langchain_tool_runs_and_returns_the_result() -> None:
    async with serve() as factory:
        tools = {
            t.name: t for t in await McpClient(URL, http_client_factory=factory).langchain_tools()
        }
        result = await tools["echo"].ainvoke({"text": "agent"})

    assert "agent" in str(result)


async def test_a_langchain_tool_error_comes_back_as_text_for_the_model_to_read() -> None:
    async with serve() as factory:
        tools = {
            t.name: t for t in await McpClient(URL, http_client_factory=factory).langchain_tools()
        }
        result = await tools["fail"].ainvoke({})

    assert "failed on purpose" in str(result)


async def test_langchain_tool_calls_are_recorded_too() -> None:
    recorder = Recorder()
    async with serve() as factory:
        client = McpClient(URL, http_client_factory=factory, record=recorder)
        tools = {t.name: t for t in await client.langchain_tools()}
        await tools["echo"].ainvoke({"text": "agent"})
        await tools["fail"].ainvoke({})

    assert [(c.tool, c.outcome) for c in recorder.calls] == [
        ("echo", "ok"),
        ("fail", "tool_error"),
    ]
    assert recorder.calls[0].arguments == '{"text":"agent"}'


class _ServerError(httpx.AsyncBaseTransport):
    """Answers every request with HTTP 500."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server blew up", request=request)


async def test_an_unexpected_server_failure_is_a_plain_mcp_error_and_is_recorded() -> None:
    recorder = Recorder()
    async with serve(wrap=lambda _inner: _ServerError()) as factory:
        client = McpClient(URL, http_client_factory=factory, record=recorder)
        with pytest.raises(McpError) as info:
            await client.call_tool("echo", {"text": "x"})

    assert not isinstance(info.value, McpConnectionError | McpTimeoutError | McpToolError)
    assert [(c.tool, c.outcome, c.attempts) for c in recorder.calls] == [("echo", "error", 1)]


async def test_an_unknown_tool_is_a_tool_error() -> None:
    async with serve() as factory:
        client = McpClient(URL, http_client_factory=factory)
        with pytest.raises(McpToolError):
            await client.call_tool("no_such_tool")


def test_client_exposes_its_url() -> None:
    assert McpClient(URL).url == URL
