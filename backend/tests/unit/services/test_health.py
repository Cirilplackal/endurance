"""Unit tests for the database, Ollama and MCP health checks."""

from collections.abc import Callable
from typing import Any, cast

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine

from app.services.health import (
    check_database,
    check_mcp,
    check_ollama,
    get_health,
    mcp_health_url,
)
from tests.factories import FakeEngine, ollama_transport

OLLAMA_URL = "http://ollama.test:11434"
MCP_URL = "http://mcp.test:8100/mcp"
TIMEOUT_S = 1.0


def _engine(reachable: bool) -> AsyncEngine:
    return cast(AsyncEngine, FakeEngine(reachable))


async def test_database_ok_when_query_succeeds() -> None:
    assert await check_database(_engine(True), TIMEOUT_S) == "ok"


async def test_database_down_when_connection_refused() -> None:
    assert await check_database(_engine(False), TIMEOUT_S) == "down"


async def test_ollama_ok_when_server_answers(
    make_ollama_client: Callable[[bool], httpx.AsyncClient],
) -> None:
    async with make_ollama_client(True) as client:
        assert await check_ollama(client, OLLAMA_URL, TIMEOUT_S) == "ok"


async def test_ollama_down_when_connection_refused(
    make_ollama_client: Callable[[bool], httpx.AsyncClient],
) -> None:
    async with make_ollama_client(False) as client:
        assert await check_ollama(client, OLLAMA_URL, TIMEOUT_S) == "down"


async def test_ollama_down_when_server_returns_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await check_ollama(client, OLLAMA_URL, TIMEOUT_S) == "down"


async def test_ollama_check_requests_model_list_on_base_url() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"models": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await check_ollama(client, f"{OLLAMA_URL}/", TIMEOUT_S)

    assert seen == [f"{OLLAMA_URL}/api/tags"]


async def test_health_reports_each_dependency_separately(
    make_ollama_client: Callable[[bool], httpx.AsyncClient],
) -> None:
    async with make_ollama_client(False) as client:
        health: Any = await get_health(_engine(True), client, OLLAMA_URL, MCP_URL, TIMEOUT_S)

    assert health.model_dump() == {"db": "ok", "ollama": "down", "mcp": "ok"}


async def test_health_reports_mcp_down_while_the_rest_is_up() -> None:
    async with httpx.AsyncClient(transport=ollama_transport(True, mcp_running=False)) as client:
        health: Any = await get_health(_engine(True), client, OLLAMA_URL, MCP_URL, TIMEOUT_S)

    assert health.model_dump() == {"db": "ok", "ollama": "ok", "mcp": "down"}


def test_mcp_liveness_url_is_the_health_route_on_the_same_host_and_port() -> None:
    assert (
        mcp_health_url("http://mcp-satellite-ops:8100/mcp")
        == "http://mcp-satellite-ops:8100/health"
    )
    assert mcp_health_url("https://tools.example.com/mcp?x=1") == "https://tools.example.com/health"


async def test_mcp_ok_when_the_health_route_answers() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"status": "ok"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await check_mcp(client, MCP_URL, TIMEOUT_S) == "ok"

    assert seen == ["http://mcp.test:8100/health"]


async def test_mcp_down_when_connection_refused() -> None:
    async with httpx.AsyncClient(transport=ollama_transport(True, mcp_running=False)) as client:
        assert await check_mcp(client, MCP_URL, TIMEOUT_S) == "down"


async def test_mcp_down_when_the_server_returns_an_error() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(503))
    ) as client:
        assert await check_mcp(client, MCP_URL, TIMEOUT_S) == "down"
