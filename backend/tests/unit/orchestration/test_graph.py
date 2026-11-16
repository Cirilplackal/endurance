"""Tests for the mission graph on an in-memory checkpointer: order, pause, approve and reject."""

from typing import Any

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.orchestration.graph import Graph, GraphNodes, build_graph, route_after_approval
from app.orchestration.state import Decision, MissionState
from app.schemas.mission import MissionPlan, MissionSpec, SafetyReport
from tests.factories import recording_nodes

CONFIG: RunnableConfig = {"configurable": {"thread_id": "7"}}
START_STATE = MissionState(
    mission_id=7,
    objective="Watch the fire near Redding.",
    region_bbox=[-123.5, 38.5, -120.5, 41.5],
    priority="high",
)
PAUSED_AT = ("await_approval",)


def _decision(approved: bool, note: str | None = None) -> Command[Decision]:
    return Command(resume=Decision(approved=approved, note=note))


async def _paused(calls: list[str], **replacements: Any) -> Graph:
    """A graph that has run up to the approval pause."""
    graph = build_graph(InMemorySaver(), recording_nodes(calls, **replacements))
    await graph.ainvoke(START_STATE, CONFIG)
    return graph


class TestRunToThePause:
    async def test_it_runs_three_nodes_and_stops_at_the_approval(self) -> None:
        calls: list[str] = []
        graph = await _paused(calls)

        assert calls == ["commander_parse", "planner_allocate", "safety_validate"]
        assert (await graph.aget_state(CONFIG)).next == PAUSED_AT

    async def test_the_stub_outputs_are_valid_schemas(self) -> None:
        graph = await _paused([])

        values = (await graph.aget_state(CONFIG)).values
        spec = MissionSpec.model_validate(values["spec"])
        assert spec.objective == "Watch the fire near Redding."
        assert spec.region_bbox == (-123.5, 38.5, -120.5, 41.5)
        assert spec.priority == "high"
        assert MissionPlan.model_validate(values["plan"]).assignments == []
        assert SafetyReport.model_validate(values["safety"]).passed is True

    async def test_the_pause_shows_the_operator_the_plan_and_the_safety_report(self) -> None:
        graph = build_graph(InMemorySaver(), recording_nodes([]))

        result = await graph.ainvoke(START_STATE, CONFIG)

        (interrupt,) = result["__interrupt__"]
        assert interrupt.value["mission_id"] == 7
        assert interrupt.value["plan"]["planner"] == "greedy_fallback"
        assert interrupt.value["safety"]["passed"] is True

    async def test_each_mission_has_its_own_history_by_thread_id(self) -> None:
        graph = build_graph(InMemorySaver(), recording_nodes([]))
        other: RunnableConfig = {"configurable": {"thread_id": "8"}}

        await graph.ainvoke(START_STATE, CONFIG)

        assert (await graph.aget_state(other)).values == {}


class TestDecision:
    async def test_approve_runs_execute_and_the_report_and_ends(self) -> None:
        calls: list[str] = []
        graph = await _paused(calls)

        await graph.ainvoke(_decision(True, "Go ahead."), CONFIG)

        assert calls[3:] == ["execute", "commander_report"]
        state = await graph.aget_state(CONFIG)
        assert state.next == ()
        assert state.values["decision"] == {"approved": True, "note": "Go ahead."}
        assert "report" in state.values

    async def test_reject_ends_the_run_without_execute_or_report(self) -> None:
        calls: list[str] = []
        graph = await _paused(calls)

        await graph.ainvoke(_decision(False, "Too risky."), CONFIG)

        assert calls == ["commander_parse", "planner_allocate", "safety_validate"]
        state = await graph.aget_state(CONFIG)
        assert state.next == ()
        assert state.values["decision"] == {"approved": False, "note": "Too risky."}
        assert "report" not in state.values


class TestRouting:
    @pytest.mark.parametrize(("approved", "expected"), [(True, "execute"), (False, "__end__")])
    def test_only_an_approved_mission_goes_on_to_execute(
        self, approved: bool, expected: str
    ) -> None:
        state = MissionState(decision=Decision(approved=approved, note=None))

        assert route_after_approval(state) == expected


class TestReplaceableNodes:
    async def test_a_node_passed_in_replaces_its_stub(self) -> None:
        async def planner(state: MissionState) -> dict[str, Any]:
            return {"plan": {"summary": "From the real planner."}}

        graph = build_graph(InMemorySaver(), GraphNodes(planner_allocate=planner))

        await graph.ainvoke(START_STATE, CONFIG)

        assert (await graph.aget_state(CONFIG)).values["plan"] == {
            "summary": "From the real planner."
        }
