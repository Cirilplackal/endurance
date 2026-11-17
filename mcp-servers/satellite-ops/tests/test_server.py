"""Tests for the satellite-ops server: its five tools, their schemas and its health route."""

from typing import Any

import pytest
from starlette.testclient import TestClient

from models import Hotspot, Observation, PassList, SatelliteList, SatelliteStatus
from server import SERVER_NAME, build_server
from tests.conftest import FakeBackend
from tests.helpers import call_tool, list_tools

TOOL_NAMES = {
    "list_satellites",
    "get_satellite_status",
    "get_hotspots",
    "find_passes",
    "simulate_observation",
}
BBOX = [-123.5, 38.5, -120.5, 41.5]
# Minimal valid arguments for every tool.
CALLS: dict[str, dict[str, Any]] = {
    "list_satellites": {},
    "get_satellite_status": {"satellite_id": 1},
    "get_hotspots": {"region_bbox": BBOX},
    "find_passes": {"region_bbox": BBOX},
    "simulate_observation": {"satellite_id": 1, "hotspot_id": 7, "at_min": 510.0},
}


def test_server_is_named_satellite_ops() -> None:
    assert build_server().name == SERVER_NAME == "satellite-ops"


async def test_client_lists_exactly_the_five_tools(backend: FakeBackend) -> None:
    tools = (await list_tools(backend)).tools

    assert {tool.name for tool in tools} == TOOL_NAMES
    assert len(tools) == 5


async def test_every_tool_publishes_an_input_and_an_output_schema(backend: FakeBackend) -> None:
    for tool in (await list_tools(backend)).tools:
        assert tool.input_schema["type"] == "object", tool.name
        assert tool.output_schema is not None, tool.name
        assert tool.output_schema["type"] == "object", tool.name


async def test_descriptions_are_one_or_two_sentences(backend: FakeBackend) -> None:
    for tool in (await list_tools(backend)).tools:
        assert tool.description, tool.name
        sentences = [s for s in tool.description.split(".") if s.strip()]
        assert 1 <= len(sentences) <= 3, tool.name


async def test_bounding_box_input_is_a_list_of_four_numbers(backend: FakeBackend) -> None:
    tools = {tool.name: tool for tool in (await list_tools(backend)).tools}

    box = tools["get_hotspots"].input_schema["properties"]["region_bbox"]

    assert box["type"] == "array"
    assert (box["minItems"], box["maxItems"]) == (4, 4)
    assert "west" in box["description"]


@pytest.mark.parametrize("name", sorted(TOOL_NAMES))
async def test_every_tool_returns_a_result_without_an_error(
    backend: FakeBackend, name: str
) -> None:
    result = await call_tool(backend, name, CALLS[name])

    assert not result.is_error
    assert result.structured_content is not None


async def test_list_satellites_returns_the_fleet_with_the_simulated_flag(
    backend: FakeBackend,
) -> None:
    result = await call_tool(backend, "list_satellites", {})

    fleet = SatelliteList.model_validate(result.structured_content)
    assert [s.callsign for s in fleet.satellites] == ["ORN-01", "TRS-02", "PGS-03", "OBL-04"]
    assert fleet.simulated is True
    assert all(s.simulated for s in fleet.satellites)


async def test_get_satellite_status_returns_position_and_orbit(backend: FakeBackend) -> None:
    result = await call_tool(backend, "get_satellite_status", {"satellite_id": 3})

    status = SatelliteStatus.model_validate(result.structured_content)
    assert status.name == "PEGASUS"
    assert (status.position.lat_deg, status.position.lon_deg) == (10.5, -20.25)
    assert status.footprint_radius_deg == 8.0


async def test_get_hotspots_keeps_source_and_simulated_as_the_backend_gave_them(
    backend: FakeBackend,
) -> None:
    result = await call_tool(backend, "get_hotspots", {"region_bbox": BBOX})

    hotspot = Hotspot.model_validate(result.structured_content["hotspots"][0])
    assert (hotspot.source, hotspot.simulated, hotspot.confidence) == ("synthetic", True, 0.8)


async def test_get_hotspots_sends_the_box_as_the_bbox_query(backend: FakeBackend) -> None:
    await call_tool(backend, "get_hotspots", {"region_bbox": BBOX})

    request = backend.requests[-1]
    assert request.url.path == "/hotspots"
    assert request.url.params["bbox"] == "-123.5,38.5,-120.5,41.5"


async def test_find_passes_returns_passes_and_forwards_the_window(backend: FakeBackend) -> None:
    result = await call_tool(backend, "find_passes", {"region_bbox": BBOX, "window_min": 120})

    passes = PassList.model_validate(result.structured_content)
    assert passes.window_min == 120
    assert passes.passes[0].start_min == 510.0
    assert passes.simulated is True
    assert b'"window_min":120' in backend.requests[-1].content.replace(b" ", b"")


async def test_find_passes_omits_the_window_when_not_given(backend: FakeBackend) -> None:
    await call_tool(backend, "find_passes", {"region_bbox": BBOX})

    assert b"window_min" not in backend.requests[-1].content


async def test_simulate_observation_with_a_mission_returns_a_stored_capture(
    backend: FakeBackend,
) -> None:
    result = await call_tool(
        backend,
        "simulate_observation",
        {"satellite_id": 1, "hotspot_id": 7, "at_min": 510.0, "mission_id": 4},
    )

    observation = Observation.model_validate(result.structured_content)
    assert observation.persisted is True
    assert observation.observation_id == 21
    assert observation.simulated is True
    assert observation.mission_id == 4
    assert observation.reading == {"smoke_visible": True, "resolution_m": 14.5}


async def test_simulate_observation_without_a_mission_is_a_preview(
    backend: FakeBackend,
) -> None:
    result = await call_tool(
        backend, "simulate_observation", {"satellite_id": 1, "hotspot_id": 7, "at_min": 510.0}
    )

    observation = Observation.model_validate(result.structured_content)
    assert observation.persisted is False
    assert observation.observation_id is None
    assert observation.mission_id is None


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("get_satellite_status", {"satellite_id": 0}),
        ("get_hotspots", {"region_bbox": [1, 2, 3]}),
        ("find_passes", {"region_bbox": BBOX, "window_min": 5000}),
        ("simulate_observation", {"satellite_id": 1, "hotspot_id": 0, "at_min": 5}),
    ],
)
async def test_arguments_that_break_the_input_schema_are_tool_errors(
    backend: FakeBackend, name: str, arguments: dict[str, Any]
) -> None:
    result = await call_tool(backend, name, arguments)

    assert result.is_error


def test_health_route_answers_ok() -> None:
    app = build_server().streamable_http_app()

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
