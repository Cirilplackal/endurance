"""Integration test: MCP client -> satellite-ops server -> backend -> Postgres, with no sockets.

The real server code from mcp-servers/satellite-ops runs in this process. Its backend client is
wired to the backend app through httpx ASGI transport, and the MCP client reaches the server
the same way, so nothing opens a network connection.
"""

import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.agents.facts import gather_facts
from app.agents.planner import plan_mission
from app.mcp.client import CallRecord, McpClient, McpToolError, ToolResult, record_call
from app.schemas.mission import MissionSpec, SensorType
from scripts.mcp_smoke import run_smoke
from tests.factories import FakeProvider

# The server is its own project. Append, not insert, so the backend tests package wins.
SERVER_DIR = Path(__file__).resolve().parents[4] / "mcp-servers" / "satellite-ops"
if str(SERVER_DIR) not in sys.path:
    sys.path.append(str(SERVER_DIR))

from backend_client import BackendClient  # type: ignore[import-not-found,unused-ignore]  # noqa: E402
from server import build_server  # type: ignore[import-not-found,unused-ignore]  # noqa: E402

URL = "http://localhost:8100/mcp"
TOOLS = {
    "list_satellites",
    "get_satellite_status",
    "get_hotspots",
    "find_passes",
    "simulate_observation",
}
TOOLS_ORDER = (
    "list_satellites",
    "get_satellite_status",
    "get_hotspots",
    "find_passes",
    "simulate_observation",
)
PORTUGAL = [-10.0, 38.0, -6.0, 42.5]
LAND = [-180, -60, 180, 75]


@asynccontextmanager
async def connected(
    app: FastAPI, record: Callable[[CallRecord], None] = record_call
) -> AsyncIterator[McpClient]:
    """An MCP client wired through the real server to `app`, all in this process.

    `record` receives every call the client makes, as in the app.
    """
    backend = BackendClient("http://backend.test", transport=httpx.ASGITransport(app=app))
    mcp_app = build_server(backend).streamable_http_app()
    async with mcp_app.router.lifespan_context(mcp_app):

        def factory(
            headers: dict[str, str] | None = None,
            timeout: httpx.Timeout | None = None,
            auth: httpx.Auth | None = None,
        ) -> httpx.AsyncClient:
            return httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mcp_app),
                base_url="http://localhost:8100",
                timeout=timeout,
            )

        yield McpClient(URL, http_client_factory=factory, record=record)


def _data(result: ToolResult) -> dict[str, Any]:
    assert result.data is not None
    return result.data


async def test_client_lists_the_five_tools(app: FastAPI) -> None:
    async with connected(app) as client:
        tools = await client.list_tools()

    assert {t.name for t in tools} == TOOLS
    assert len(tools) == 5
    assert all(t.output_schema is not None for t in tools)


async def test_langchain_tools_are_the_five_tools_with_matching_schemas(app: FastAPI) -> None:
    async with connected(app) as client:
        mcp_tools = {t.name: t for t in await client.list_tools()}
        lc_tools = await client.langchain_tools()

    assert len(lc_tools) == 5
    assert {t.name for t in lc_tools} == TOOLS
    for tool in lc_tools:
        assert tool.args_schema == mcp_tools[tool.name].input_schema


async def test_fleet_tools_return_the_seeded_satellites(app: FastAPI) -> None:
    async with connected(app) as client:
        fleet = _data(await client.call_tool("list_satellites"))
        status = _data(await client.call_tool("get_satellite_status", {"satellite_id": 1}))

    callsigns = [s["callsign"] for s in fleet["satellites"]]
    assert callsigns == ["ORN-01", "TRS-02", "PGS-03", "OBL-04"]
    assert fleet["simulated"] is True
    assert status["name"] == "ORION"
    assert -90 <= status["position"]["lat_deg"] <= 90


async def test_unknown_satellite_is_a_tool_error_naming_it(app: FastAPI) -> None:
    async with connected(app) as client:
        with pytest.raises(McpToolError, match="Satellite 99 does not exist"):
            await client.call_tool("get_satellite_status", {"satellite_id": 99})


async def test_get_hotspots_returns_synthetic_hotspots_with_their_source(app: FastAPI) -> None:
    async with connected(app) as client:
        hotspots = _data(await client.call_tool("get_hotspots", {"region_bbox": PORTUGAL}))[
            "hotspots"
        ]

    assert len(hotspots) == 5
    assert all(h["source"] == "synthetic" and h["simulated"] is True for h in hotspots)


async def test_a_pass_found_through_the_tools_can_be_observed(app: FastAPI) -> None:
    async with connected(app) as client:
        found = _data(
            await client.call_tool("find_passes", {"region_bbox": LAND, "window_min": 240})
        )
        first = found["passes"][0]
        args = {
            "satellite_id": first["satellite_id"],
            "hotspot_id": first["hotspot_id"],
            "at_min": first["start_min"],
        }
        observed = _data(await client.call_tool("simulate_observation", args))
        again = _data(await client.call_tool("simulate_observation", args))
        with pytest.raises(McpToolError, match="footprint"):
            await client.call_tool(
                "simulate_observation", {**args, "at_min": first["end_min"] + 30}
            )

    assert observed["persisted"] is False
    assert observed["simulated"] is True
    assert observed == again


async def test_smoke_script_reports_five_of_five_passed(app: FastAPI) -> None:
    async with connected(app) as client:
        results = await run_smoke(client)

    assert [r.tool for r in results] == list(TOOLS_ORDER)
    assert all(r.passed for r in results), [r for r in results if not r.passed]


async def test_smoke_script_reports_a_failing_tool_without_raising(app: FastAPI) -> None:
    async with connected(app) as client:
        real_call = client.call_tool

        async def failing(name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
            if name == "get_hotspots":
                raise McpToolError("backend exploded")
            return await real_call(name, arguments)

        client.call_tool = failing  # type: ignore[method-assign]
        results = await run_smoke(client)

    by_tool = {r.tool: r for r in results}
    assert not by_tool["get_hotspots"].passed
    assert "backend exploded" in by_tool["get_hotspots"].detail
    assert by_tool["list_satellites"].passed


async def test_the_planner_plans_from_facts_gathered_through_the_real_tools(app: FastAPI) -> None:
    picks = (
        '{"picks": [{"pass_number": 1, "reason": "The strongest fire first."}],'
        ' "summary": "One look."}'
    )
    async with connected(app) as client:
        facts = await gather_facts(await client.langchain_tools(), tuple(LAND))  # type: ignore[arg-type]

    spec = MissionSpec(
        objective="Check the fires.",
        region_bbox=tuple(LAND),
        required_capabilities=[SensorType.THERMAL, SensorType.OPTICAL, SensorType.RADAR],
    )
    outcome = await plan_mission(FakeProvider(picks), spec, facts)

    assert [s.id for s in facts.satellites] == [1, 2, 3, 4]
    assert facts.hotspots
    assert facts.passes
    assert outcome.plan.planner == "llm"
    assert outcome.report.passed
