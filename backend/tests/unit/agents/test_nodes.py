"""Tests for the real graph nodes on an in-memory checkpointer, with a fake model and fake tools."""

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import app.agents
from app.agents.commander import CapabilityChoice
from app.agents.nodes import CountingProvider, build_nodes
from app.agents.report import ReportRecords
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import GraphNodes, build_graph
from app.orchestration.state import MissionState
from app.schemas.mission import MissionPlan, MissionSpec, SafetyReport, SensorType
from tests.factories import FakeProvider, FakeTools
from tests.unit.agents.helpers import T0, hotspot, make_pass, sat

CONFIG: RunnableConfig = {"configurable": {"thread_id": "1"}}
START = MissionState(
    mission_id=1,
    objective="Watch the fire near Redding.",
    region_bbox=[-123.5, 38.5, -120.5, 41.5],
    priority="high",
)
CAPABILITIES = '{"required_capabilities": ["thermal", "optical"]}'
PICKS = (
    '{"picks": [{"pass_number": 1, "reason": "Thermal first."},'
    ' {"pass_number": 2, "reason": "Then optical."}], "summary": "Two looks."}'
)


def tools() -> FakeTools:
    return FakeTools(
        satellites=[sat(1, SensorType.THERMAL), sat(2, SensorType.OPTICAL)],
        passes=[make_pass(1, 1, T0 + 10, "thermal"), make_pass(2, 1, T0 + 30, "optical")],
        hotspots=[hotspot(1, 390.0)],
        sim_time_min=T0,
    )


async def run(provider: FakeProvider, fake: FakeTools) -> dict[str, Any]:
    graph = build_graph(InMemorySaver(), build_nodes(provider, fake.source))
    return await graph.ainvoke(START, CONFIG)


class TestFromObjectiveToPlan:
    async def test_a_mission_reaches_the_approval_pause_with_a_safe_plan(self) -> None:
        provider = FakeProvider(CAPABILITIES, PICKS)

        result = await run(provider, tools())

        assert "__interrupt__" in result
        spec = MissionSpec.model_validate(result["spec"])
        plan = MissionPlan.model_validate(result["plan"])
        safety = SafetyReport.model_validate(result["safety"])
        assert spec.required_capabilities == [SensorType.THERMAL, SensorType.OPTICAL]
        assert spec.region_bbox == (-123.5, 38.5, -120.5, 41.5)
        assert plan.planner == "llm"
        assert [a.satellite_id for a in plan.assignments] == [1, 2]
        assert safety == SafetyReport(passed=True, issues=[])

    async def test_a_bad_planner_reply_still_gives_a_safe_greedy_plan_labelled_as_such(
        self,
    ) -> None:
        provider = FakeProvider(CAPABILITIES, "not json", "still not json")

        result = await run(provider, tools())

        plan = MissionPlan.model_validate(result["plan"])
        assert plan.planner == "greedy_fallback"
        assert plan.assignments
        assert SafetyReport.model_validate(result["safety"]).passed

    async def test_the_pause_hands_the_operator_the_plan_and_the_safety_report(self) -> None:
        result = await run(FakeProvider(CAPABILITIES, PICKS), tools())

        (interrupt,) = result["__interrupt__"]
        assert interrupt.value["plan"]["planner"] == "llm"
        assert interrupt.value["safety"]["passed"] is True

    async def test_the_model_is_asked_twice_in_all_once_to_parse_and_once_to_plan(self) -> None:
        provider = FakeProvider(CAPABILITIES, PICKS)

        await run(provider, tools())

        assert len(provider.calls) == 2
        assert "Objective: Watch the fire near Redding." in provider.calls[0][1]
        assert "Candidate passes:" in provider.calls[1][1]


class TestFactsComeFromTools:
    async def test_every_fact_the_planner_used_came_through_a_tool_call(self) -> None:
        fake = tools()

        result = await run(FakeProvider(CAPABILITIES, PICKS), fake)

        assert fake.called == ["get_hotspots", "list_satellites", "find_passes"]
        # The facts kept for the safety step are exactly what those calls returned.
        facts = result["facts"]
        assert [s["id"] for s in facts["satellites"]] == [1, 2]
        assert [p["hotspot_id"] for p in facts["passes"]] == [1, 1]
        assert [h["id"] for h in facts["hotspots"]] == [1]

    async def test_the_tools_are_loaded_when_a_plan_needs_them_and_then_kept(self) -> None:
        fake = tools()
        assert fake.source_calls == 0

        state = MissionState(
            **START,
            spec=MissionSpec(
                objective="x",
                region_bbox=(-123.5, 38.5, -120.5, 41.5),
                required_capabilities=[SensorType.THERMAL],
            ).model_dump(mode="json"),
        )
        provider = FakeProvider(PICKS)
        nodes = build_nodes(provider, fake.source)
        await nodes.planner_allocate(state)
        await nodes.planner_allocate(state)

        assert fake.source_calls == 1

    async def test_a_tool_source_that_fails_ends_the_mission_with_a_reason(self) -> None:
        async def broken() -> list[object]:
            raise ConnectionError("no server")

        nodes = build_nodes(FakeProvider(CAPABILITIES), broken)  # type: ignore[arg-type]
        graph = build_graph(InMemorySaver(), nodes)

        with pytest.raises(MissionFailedError, match="MCP server could not be reached"):
            await graph.ainvoke(START, CONFIG)

    async def test_with_no_pass_in_the_region_the_mission_fails_saying_so(self) -> None:
        fake = FakeTools([sat(1)], [], [hotspot()], sim_time_min=T0)

        with pytest.raises(MissionFailedError, match="nothing to plan"):
            await run(FakeProvider('{"required_capabilities": ["thermal"]}'), fake)


class TestSafetyNode:
    async def test_a_plan_that_fails_the_check_is_refused(self) -> None:
        fake = tools()
        nodes = build_nodes(FakeProvider(), fake.source)
        plan = {
            "assignments": [
                {"satellite_id": 1, "hotspot_id": 1, "start_min": T0 + 999, "reason": "x."}
            ],
            "summary": "A plan nobody can fly.",
            "planner": "llm",
        }
        state = MissionState(
            **START,
            spec={
                "objective": "x",
                "region_bbox": [-123.5, 38.5, -120.5, 41.5],
                "required_capabilities": ["thermal"],
                "priority": "normal",
            },
            plan=plan,
            facts={
                "sim_time_min": T0,
                "satellites": [
                    {
                        "id": 1,
                        "sensor_type": "thermal",
                        "status": "available",
                        "battery_pct": 100.0,
                        "storage_pct": 0.0,
                    }
                ],
                "passes": [],
                "hotspots": [],
            },
        )

        with pytest.raises(MissionFailedError, match="failed the safety check"):
            await nodes.safety_validate(state)


async def audit_notes(provider: FakeProvider) -> dict[str, dict[str, Any]]:
    """The audit note each node returned on its way to the approval pause, by node name."""
    graph = build_graph(InMemorySaver(), build_nodes(provider, tools().source))
    notes: dict[str, dict[str, Any]] = {}
    async for chunk in graph.astream(START, CONFIG, stream_mode="updates"):
        for node, update in chunk.items():
            if update and "audit" in update:
                notes[node] = update["audit"]
    return notes


class TestAuditNotes:
    async def test_a_node_that_calls_the_model_names_it_and_counts_the_calls(self) -> None:
        notes = await audit_notes(FakeProvider(CAPABILITIES, PICKS))

        assert notes["commander_parse"] == {
            "model": "fake:model",
            "llm_calls": 1,
            "retry": False,
            "fallback": False,
        }
        assert notes["planner_allocate"]["model"] == "fake:model"
        assert notes["planner_allocate"]["llm_calls"] == 1

    async def test_the_safety_check_makes_no_model_call(self) -> None:
        notes = await audit_notes(FakeProvider(CAPABILITIES, PICKS))

        assert notes["safety_validate"] == {
            "model": None,
            "llm_calls": 0,
            "retry": False,
            "fallback": False,
        }

    async def test_a_bad_first_reply_is_a_retry(self) -> None:
        notes = await audit_notes(FakeProvider("not json", CAPABILITIES, PICKS))

        assert (notes["commander_parse"]["llm_calls"], notes["commander_parse"]["retry"]) == (
            2,
            True,
        )
        assert notes["planner_allocate"]["retry"] is False

    async def test_a_planner_that_gave_up_on_the_model_is_a_fallback_after_a_retry(self) -> None:
        notes = await audit_notes(FakeProvider(CAPABILITIES, "not json", "still not json"))

        planner = notes["planner_allocate"]
        assert (planner["llm_calls"], planner["retry"], planner["fallback"]) == (2, True, True)

    async def test_a_model_that_cannot_be_reached_for_the_plan_is_a_fallback(self) -> None:
        notes = await audit_notes(FakeProvider(CAPABILITIES, ConnectionError("down")))

        planner = notes["planner_allocate"]
        assert (planner["llm_calls"], planner["fallback"]) == (1, True)


class TestTheCountingProvider:
    async def test_it_counts_each_call_and_returns_the_answer_unchanged(self) -> None:
        inner = FakeProvider(CAPABILITIES, CAPABILITIES)
        counted = CountingProvider(inner)

        first = await counted.generate_structured(system="s", user="u", schema=CapabilityChoice)
        await counted.generate_structured(system="s", user="u", schema=CapabilityChoice)

        assert counted.calls == 2
        assert first.required_capabilities == [SensorType.THERMAL, SensorType.OPTICAL]
        assert counted.name == "fake:model"

    def test_with_no_call_the_note_names_no_model(self) -> None:
        assert CountingProvider(FakeProvider()).note()["model"] is None

    async def test_two_counters_do_not_share_a_count(self) -> None:
        inner = FakeProvider(CAPABILITIES)
        one, two = CountingProvider(inner), CountingProvider(inner)

        await one.generate_structured(system="s", user="u", schema=CapabilityChoice)

        assert (one.calls, two.calls) == (1, 0)


class TestReportNode:
    def test_without_a_record_source_the_report_is_still_the_stub(self) -> None:
        nodes = build_nodes(FakeProvider(), tools().source)

        assert nodes.commander_report is GraphNodes().commander_report

    async def test_with_a_record_source_the_report_has_facts_and_the_models_narrative(self) -> None:
        async def source(mission_id: int) -> ReportRecords:
            assert mission_id == 1
            return ReportRecords(observations=[], callsigns={1: "PGS-03", 2: "ORN-01"})

        reply = '{"summary": "Nothing was stored yet.", "follow_ups": []}'
        provider = FakeProvider(CAPABILITIES, PICKS, reply)
        graph = build_graph(InMemorySaver(), build_nodes(provider, tools().source, source))
        await graph.ainvoke(START, CONFIG)

        final = await graph.ainvoke(Command(resume={"approved": True, "note": None}), CONFIG)

        report = final["report"]
        assert report["narrative"]["source"] == "llm"
        assert report["facts"]["planned"] == 2
        assert [s["callsign"] for s in report["facts"]["satellites"]] == ["PGS-03", "ORN-01"]
        assert report["summary"] == "Nothing was stored yet."


class TestAgentsReachTheWorldOnlyThroughMcp:
    """The agents may not import the database, the services, the HTTP client or the backend API."""

    FORBIDDEN = ("sqlalchemy", "httpx", "app.services", "app.models", "app.api", "app.core.db")

    def test_no_agent_module_imports_a_way_around_the_tools(self) -> None:
        folder = Path(app.agents.__file__).parent
        offenders: list[str] = []
        for source in sorted(folder.glob("*.py")):
            for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                offenders += [
                    f"{source.name}: {name}" for name in names if name.startswith(self.FORBIDDEN)
                ]

        assert offenders == []

    async def test_the_plan_is_built_with_no_data_but_the_tools_gave(self) -> None:
        # Facts that exist nowhere else: if the planner reached for anything but the tools it
        # could not know satellite 77 or hotspot 4242.
        fake = FakeTools(
            satellites=[sat(77, SensorType.THERMAL)],
            passes=[make_pass(77, 4242, T0 + 3, "thermal")],
            hotspots=[hotspot(4242, 380.0)],
            sim_time_min=T0,
        )
        picks = json.dumps(
            {"picks": [{"pass_number": 1, "reason": "Only one."}], "summary": "One."}
        )

        result = await run(FakeProvider('{"required_capabilities": ["thermal"]}', picks), fake)

        plan = MissionPlan.model_validate(result["plan"])
        assert [(a.satellite_id, a.hotspot_id) for a in plan.assignments] == [(77, 4242)]
