"""Tests for gathering facts through MCP tools."""

import pytest
from langchain_core.tools import StructuredTool

from app.agents.facts import (
    PLAN_WINDOW_MIN,
    call_mcp_tool,
    facts_from_json,
    facts_to_json,
    gather_facts,
)
from app.orchestration.errors import MissionFailedError
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteStatus
from tests.factories import FakeTools
from tests.unit.agents.helpers import T0, hotspot, make_pass, sat

BBOX = (-123.5, 38.5, -120.5, 41.5)


def tools(fail: dict[str, str] | None = None) -> FakeTools:
    return FakeTools(
        satellites=[sat(1), sat(2, SensorType.OPTICAL, SatelliteStatus.TASKED, 42.5, 10.0)],
        passes=[make_pass(1, 1, T0 + 5)],
        hotspots=[hotspot(1, 380.0, 0.9)],
        sim_time_min=T0,
        fail=fail,
    )


class TestGatherFacts:
    async def test_it_calls_the_three_tools_in_the_fixed_order(self) -> None:
        fake = tools()

        await gather_facts(fake.tools, BBOX)

        assert fake.called == ["get_hotspots", "list_satellites", "find_passes"]

    async def test_it_asks_for_the_region_and_the_longest_window(self) -> None:
        fake = tools()

        await gather_facts(fake.tools, BBOX)

        region = list(BBOX)
        assert fake.calls == [
            ("get_hotspots", {"region_bbox": region}),
            ("list_satellites", {}),
            ("find_passes", {"region_bbox": region, "window_min": PLAN_WINDOW_MIN}),
        ]

    async def test_it_turns_the_tool_results_into_typed_facts(self) -> None:
        facts = await gather_facts(tools().tools, BBOX)

        assert facts.sim_time_min == T0
        assert [(s.id, s.sensor_type, s.status) for s in facts.satellites] == [
            (1, SensorType.THERMAL, SatelliteStatus.AVAILABLE),
            (2, SensorType.OPTICAL, SatelliteStatus.TASKED),
        ]
        assert facts.satellites[1].battery_pct == 42.5
        assert [(p.satellite_id, p.hotspot_id, p.start_min) for p in facts.passes] == [
            (1, 1, T0 + 5)
        ]
        assert facts.hotspots[0].brightness_k == 380.0

    async def test_a_tool_that_reports_an_error_fails_the_mission_with_its_message(self) -> None:
        fake = tools(fail={"find_passes": "Backend is not reachable at http://backend."})

        with pytest.raises(MissionFailedError, match="find_passes failed: Backend is not"):
            await gather_facts(fake.tools, BBOX)

    async def test_a_missing_tool_fails_the_mission(self) -> None:
        fake = tools()
        without = [t for t in fake.tools if t.name != "list_satellites"]

        with pytest.raises(MissionFailedError, match="does not offer the tool list_satellites"):
            await gather_facts(without, BBOX)


class TestCallMcpTool:
    async def test_an_exception_from_the_tool_fails_the_mission(self) -> None:
        async def get_hotspots() -> str:
            """A tool whose server has gone away."""
            raise ConnectionError("server gone")

        tool = StructuredTool.from_function(coroutine=get_hotspots)

        with pytest.raises(MissionFailedError, match="get_hotspots failed: server gone"):
            await call_mcp_tool(tool, {})

    async def test_a_result_that_is_not_an_object_is_refused(self) -> None:
        fake = tools(fail={"list_satellites": "[1, 2, 3]"})
        tool = next(t for t in fake.tools if t.name == "list_satellites")

        with pytest.raises(MissionFailedError, match="unexpected"):
            await call_mcp_tool(tool, {})


class TestSavedFacts:
    async def test_facts_survive_a_round_trip_through_json(self) -> None:
        facts = await gather_facts(tools().tools, BBOX)

        assert facts_from_json(facts_to_json(facts)) == facts

    async def test_the_saved_form_is_plain_json(self) -> None:
        import json

        facts = await gather_facts(tools().tools, BBOX)

        assert json.loads(json.dumps(facts_to_json(facts))) == facts_to_json(facts)
