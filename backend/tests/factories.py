"""Test doubles: a fake engine, Ollama transport, fake LLMs, sim clocks and graph nodes."""

import json
from dataclasses import asdict
from datetime import timedelta
from types import TracebackType
from typing import Any

import httpx
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from app.agents.safety import SatelliteSnapshot
from app.llm.provider import LLMOutputError
from app.models import Satellite
from app.orchestration.graph import (
    GraphNodes,
    Node,
    stub_commander_parse,
    stub_commander_report,
    stub_execute,
    stub_planner_allocate,
    stub_safety_validate,
)
from app.orchestration.state import MissionState
from app.schemas.hotspot import HotspotRead
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteStatus
from app.simulation.clock import SimClock, sim_datetime
from app.simulation.constants import SIM_EPOCH
from app.simulation.pass_finder import Pass

VALID_MISSION_SPEC_JSON = (
    '{"objective": "Monitor the fire north of Los Angeles.",'
    ' "region_bbox": [-119.0, 34.0, -118.0, 35.0],'
    ' "required_capabilities": ["thermal", "optical"],'
    ' "priority": "high"}'
)


def fake_chat(*replies: str) -> FakeListChatModel:
    """Return a chat model that answers with `replies` in order, without a network."""
    return FakeListChatModel(responses=list(replies))


class FakeProvider:
    """Stands in for an LLMProvider; validates each canned reply against the schema.

    A reply that is an exception is raised instead. Every call is kept in `calls` as
    `(system, user)`, so a test can read the prompts and count the replies used.
    """

    name = "fake:model"

    def __init__(self, *replies: str | Exception) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    async def generate_structured[T: BaseModel](
        self, *, system: str, user: str, schema: type[T]
    ) -> T:
        """Return the next canned reply as `schema`, or raise `LLMOutputError`."""
        self.calls.append((system, user))
        raw = self._replies.pop(0)
        if isinstance(raw, Exception):
            raise raw
        try:
            return schema.model_validate_json(raw)
        except ValueError as exc:
            raise LLMOutputError(str(exc).splitlines()[0], raw) from exc


class FakeTools:
    """The three MCP tools the planner uses, answering from fixed data and noting each call.

    `calls` holds `(tool name, arguments)`; `fail` maps a tool name to the plain-text error it
    returns instead of data, as an MCP tool error comes back to a LangChain agent.
    """

    def __init__(
        self,
        satellites: list[SatelliteSnapshot],
        passes: list[Pass],
        hotspots: list[HotspotRead],
        sim_time_min: float = 0.0,
        fail: dict[str, str] | None = None,
        refuse: dict[tuple[int, int], str] | None = None,
        store: bool = True,
    ) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.source_calls = 0
        self._fail = fail or {}
        # Captures the backend would refuse, by (satellite ID, hotspot ID), with its message.
        self._refuse = refuse or {}
        self._store = store
        self._data: dict[str, dict[str, Any]] = {
            "get_hotspots": {
                "retrieved_at": None,
                "hotspots": [h.model_dump(mode="json") for h in hotspots],
            },
            "list_satellites": {
                "sim_time_min": sim_time_min,
                "simulated": True,
                "satellites": [
                    {
                        "id": s.id,
                        "sensor_type": s.sensor_type.value,
                        "status": s.status.value,
                        "battery_pct": s.battery_pct,
                        "storage_pct": s.storage_pct,
                    }
                    for s in satellites
                ],
            },
            "find_passes": {
                "sim_time_min": sim_time_min,
                "window_min": 1440.0,
                "simulated": True,
                "passes": [asdict(p) for p in passes],
            },
        }

    def _answer(self, name: str, arguments: dict[str, Any]) -> str:
        self.calls.append((name, arguments))
        return self._fail.get(name) or json.dumps(self._data[name])

    def _capture(self, arguments: dict[str, Any]) -> str:
        """The answer of `simulate_observation`: a stored capture, or the backend refusal text."""
        self.calls.append(("simulate_observation", arguments))
        refusal = self._refuse.get((arguments["satellite_id"], arguments["hotspot_id"]))
        if refusal is not None:
            return refusal
        stored_ids = [c for c in self.calls if c[0] == "simulate_observation"]
        return json.dumps(
            {
                "mission_id": arguments.get("mission_id"),
                "observation_id": len(stored_ids) if self._store else None,
                "satellite_id": arguments["satellite_id"],
                "hotspot_id": arguments["hotspot_id"],
                "captured_at_min": arguments["at_min"],
                "simulated": True,
                "persisted": self._store,
            }
        )

    @property
    def tools(self) -> list[BaseTool]:
        """The tools, as LangChain tools."""

        async def get_hotspots(region_bbox: list[float]) -> str:
            """Hotspots in a region."""
            return self._answer("get_hotspots", {"region_bbox": region_bbox})

        async def list_satellites() -> str:
            """The fleet."""
            return self._answer("list_satellites", {})

        async def find_passes(region_bbox: list[float], window_min: float | None = None) -> str:
            """Passes over a region."""
            return self._answer(
                "find_passes", {"region_bbox": region_bbox, "window_min": window_min}
            )

        async def simulate_observation(
            satellite_id: int, hotspot_id: int, at_min: float, mission_id: int | None = None
        ) -> str:
            """Simulate one capture."""
            arguments = {"satellite_id": satellite_id, "hotspot_id": hotspot_id, "at_min": at_min}
            if mission_id is not None:
                arguments["mission_id"] = mission_id
            return self._capture(arguments)

        return [
            StructuredTool.from_function(coroutine=fn, name=fn.__name__)
            for fn in (get_hotspots, list_satellites, find_passes, simulate_observation)
        ]

    async def source(self) -> list[BaseTool]:
        """A tool source for `build_nodes`; counts how often it is asked."""
        self.source_calls += 1
        return self.tools

    @property
    def called(self) -> list[str]:
        """The names of the tools called, in order."""
        return [name for name, _ in self.calls]


class FakeClock:
    """Deterministic clock: each call advances by `step_s` seconds."""

    def __init__(self, step_s: float) -> None:
        self._step_s = step_s
        self._now_s = 0.0

    def __call__(self) -> float:
        self._now_s += self._step_s
        return self._now_s


class FakeConnection:
    """Stands in for an AsyncConnection; accepts any statement."""

    async def execute(self, _statement: object) -> None:
        """Pretend the statement ran."""

    async def __aenter__(self) -> FakeConnection:
        return self

    async def __aexit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        return None


class FakeEngine:
    """Stands in for an AsyncEngine; `reachable=False` simulates Postgres being down."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable

    def connect(self) -> FakeConnection:
        """Return a connection, or fail the way a refused socket does."""
        if not self.reachable:
            raise ConnectionRefusedError("postgres is not reachable")
        return FakeConnection()


def ollama_transport(running: bool, mcp_running: bool = True) -> httpx.MockTransport:
    """Return a transport that answers like Ollama (`/api/tags`) and the MCP server (`/health`).

    Each is refused when its flag is false, so a test can stop one without the other.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        is_mcp = request.url.path == "/health"
        if not (mcp_running if is_mcp else running):
            raise httpx.ConnectError("connection refused", request=request)
        if is_mcp:
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(200, json={"models": []})

    return httpx.MockTransport(handler)


def stepping_sim_clock(step_s: float) -> SimClock:
    """Return a sim clock at 1 sim minute per second whose real time advances `step_s` per read."""
    real_clock = FakeClock(step_s)
    return SimClock(speed=1.0, now=lambda: SIM_EPOCH + timedelta(seconds=real_clock()))


def orion(**overrides: object) -> Satellite:
    """Return an unsaved ORION row as seeded, with any column overridden."""
    values: dict[str, object] = {
        "id": 1,
        "name": "ORION",
        "callsign": "ORN-01",
        "capability": "Optical imaging",
        "sensor_type": SensorType.OPTICAL,
        "status": SatelliteStatus.AVAILABLE,
        "inclination_deg": 65.0,
        "raan_deg": 0.0,
        "period_min": 95.0,
        "phase_rad": 0.0,
        "altitude_km": 526.0,
        "footprint_radius_deg": 8.0,
        "battery_pct": 100.0,
        "storage_pct": 0.0,
        "updated_at": sim_datetime(0.0),
    }
    return Satellite(**(values | overrides))


def recording_nodes(calls: list[str], **replacements: Node) -> GraphNodes:
    """The stub nodes, each noting its name in `calls` before it runs; `replacements` swap one."""
    stubs: dict[str, Node] = {
        "commander_parse": stub_commander_parse,
        "planner_allocate": stub_planner_allocate,
        "safety_validate": stub_safety_validate,
        "execute": stub_execute,
        "commander_report": stub_commander_report,
    }
    stubs.update(replacements)

    def record(name: str, node: Node) -> Node:
        async def run(state: MissionState) -> dict[str, Any]:
            calls.append(name)
            return await node(state)

        return run

    return GraphNodes(**{name: record(name, node) for name, node in stubs.items()})
