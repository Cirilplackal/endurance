"""Tests for the execute node: it walks the plan in time order and uses only MCP tools."""

from typing import Any

import pytest

from app.agents.nodes import build_nodes
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import stub_commander_report
from app.orchestration.state import MissionState
from app.schemas.mission import Assignment, MissionPlan, SensorType
from tests.factories import FakeProvider, FakeTools
from tests.unit.agents.helpers import T0, assign, hotspot, make_pass, sat


def plan_of(*assignments: Assignment) -> dict[str, Any]:
    return MissionPlan(assignments=list(assignments), summary="A plan.", planner="llm").model_dump(
        mode="json"
    )


def state(*assignments: Assignment) -> MissionState:
    return MissionState(mission_id=8, plan=plan_of(*assignments))


def tools(**kwargs: Any) -> FakeTools:
    return FakeTools(
        satellites=[sat(1, SensorType.THERMAL), sat(2, SensorType.OPTICAL)],
        passes=[make_pass(1, 1, T0), make_pass(2, 1, T0 + 5, "optical")],
        hotspots=[hotspot(1)],
        sim_time_min=T0,
        **kwargs,
    )


async def execute(fake: FakeTools, current: MissionState) -> dict[str, Any]:
    return await build_nodes(FakeProvider(), fake.source).execute(current)


class TestWalkingThePlan:
    async def test_it_captures_each_assignment_through_the_tool_with_the_mission_id(self) -> None:
        fake = tools()

        await execute(fake, state(assign(1, 1, T0), assign(2, 1, T0 + 5)))

        assert fake.calls == [
            (
                "simulate_observation",
                {"satellite_id": 1, "hotspot_id": 1, "at_min": T0, "mission_id": 8},
            ),
            (
                "simulate_observation",
                {"satellite_id": 2, "hotspot_id": 1, "at_min": T0 + 5, "mission_id": 8},
            ),
        ]

    async def test_it_walks_the_assignments_in_time_order_whatever_the_plan_order(self) -> None:
        fake = tools()

        await execute(fake, state(assign(2, 1, T0 + 5), assign(1, 1, T0)))

        assert [args["at_min"] for _, args in fake.calls] == [T0, T0 + 5]

    async def test_it_records_every_stored_capture_with_its_observation_id(self) -> None:
        result = await execute(tools(), state(assign(1, 1, T0), assign(2, 1, T0 + 5)))

        captured = result["execution"]["captured"]
        assert [(c["satellite_id"], c["start_min"], c["observation_id"]) for c in captured] == [
            (1, T0, 1),
            (2, T0 + 5, 2),
        ]
        assert result["execution"]["skipped"] == []

    async def test_it_uses_nothing_but_the_tools_it_was_given(self) -> None:
        fake = tools()

        await execute(fake, state(assign(1, 1, T0)))

        assert fake.called == ["simulate_observation"]
        assert fake.source_calls == 1


class TestSkips:
    async def test_a_capture_the_backend_refuses_is_skipped_and_recorded_with_its_reason(
        self,
    ) -> None:
        fake = tools(
            refuse={(2, 1): "OBL-04 cannot capture: battery 9% is not above the 10% limit."}
        )

        result = await execute(fake, state(assign(1, 1, T0), assign(2, 1, T0 + 5)))

        execution = result["execution"]
        assert [c["satellite_id"] for c in execution["captured"]] == [1]
        assert execution["skipped"] == [
            {
                "satellite_id": 2,
                "hotspot_id": 1,
                "start_min": T0 + 5,
                "reason": "OBL-04 cannot capture: battery 9% is not above the 10% limit.",
            }
        ]

    async def test_the_run_goes_on_after_a_skip(self) -> None:
        fake = tools(refuse={(1, 1): "ORN-01 is offline."})

        result = await execute(fake, state(assign(1, 1, T0), assign(2, 1, T0 + 5)))

        assert len(fake.calls) == 2
        assert len(result["execution"]["captured"]) == 1

    async def test_a_capture_the_tool_did_not_store_is_skipped(self) -> None:
        # A preview answer (not persisted) is not evidence, so it must not count as a capture.
        fake = tools(store=False)

        with pytest.raises(MissionFailedError, match="No capture succeeded"):
            await execute(fake, state(assign(1, 1, T0)))

    async def test_the_mission_fails_with_the_first_reason_when_no_capture_succeeds(self) -> None:
        fake = tools(refuse={(1, 1): "ORN-01 is offline.", (2, 1): "OBL-04 is offline."})

        with pytest.raises(MissionFailedError) as failed:
            await execute(fake, state(assign(1, 1, T0), assign(2, 1, T0 + 5)))

        assert "No capture succeeded" in str(failed.value)
        assert "ORN-01 is offline." in str(failed.value)


class TestTheReport:
    async def test_the_report_counts_stored_and_skipped_captures(self) -> None:
        execution = {
            "captured": [{"satellite_id": 1}, {"satellite_id": 2}],
            "skipped": [{"satellite_id": 3, "reason": "offline"}],
        }

        report = (await stub_commander_report(MissionState(execution=execution)))["report"]

        assert report["observations"] == 2
        assert report["skipped"] == [{"satellite_id": 3, "reason": "offline"}]
        assert "2 of 3 planned captures stored; 1 skipped" in report["summary"]

    async def test_without_an_execution_the_report_is_the_fixed_stub(self) -> None:
        report = (await stub_commander_report(MissionState()))["report"]

        assert report["observations"] == 0
