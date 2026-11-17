"""The mission graph: parse, plan, check, wait for the operator, execute, report.

commander_parse -> planner_allocate -> safety_validate -> await_approval -> execute ->
commander_report, and a rejection ends the run at await_approval. The nodes here are stubs with
fixed output; the real ones replace them through `GraphNodes` (#41, Sprint 5 and Sprint 6).
"""

from dataclasses import dataclass
from typing import Any, Protocol

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from app.orchestration.state import Decision, MissionState
from app.schemas.mission import MissionPlan, MissionSpec, SafetyReport, SensorType


class Node(Protocol):
    """A graph node: reads the state and returns the keys it changes."""

    async def __call__(self, state: MissionState) -> dict[str, Any]: ...


Graph = CompiledStateGraph[MissionState, None, MissionState, MissionState]

# Node names; the runner also reads them from the checkpoint.
COMMANDER_PARSE = "commander_parse"
PLANNER_ALLOCATE = "planner_allocate"
SAFETY_VALIDATE = "safety_validate"
AWAIT_APPROVAL = "await_approval"
EXECUTE = "execute"
COMMANDER_REPORT = "commander_report"


async def stub_commander_parse(state: MissionState) -> dict[str, Any]:
    """Stub: ask for a thermal capture of the operator's region."""
    spec = MissionSpec(
        objective=state["objective"],
        region_bbox=tuple(state["region_bbox"]),
        required_capabilities=[SensorType.THERMAL],
        priority=state["priority"],
    )
    return {"spec": spec.model_dump(mode="json")}


async def stub_planner_allocate(state: MissionState) -> dict[str, Any]:
    """Stub: a plan with no assignments."""
    plan = MissionPlan(
        assignments=[],
        summary="Stub plan with no assignments; the real planner arrives in E4.4.",
        planner="greedy_fallback",
    )
    return {"plan": plan.model_dump(mode="json")}


async def stub_safety_validate(state: MissionState) -> dict[str, Any]:
    """Stub: report that every check passed."""
    return {"safety": SafetyReport(passed=True, issues=[]).model_dump(mode="json")}


async def stub_execute(state: MissionState) -> dict[str, Any]:
    """Stub: execute nothing."""
    return {}


async def stub_commander_report(state: MissionState) -> dict[str, Any]:
    """Stub: a fixed closing report, or a count of the captures if the run executed any."""
    execution = state.get("execution")
    if execution is None:
        return {
            "report": {"summary": "Stub report: the mission ran to its end.", "observations": 0}
        }
    stored, skipped = len(execution["captured"]), execution["skipped"]
    return {
        "report": {
            "summary": f"{stored} of {stored + len(skipped)} planned captures stored; "
            f"{len(skipped)} skipped.",
            "observations": stored,
            "skipped": skipped,
        }
    }


@dataclass(frozen=True)
class GraphNodes:
    """The replaceable nodes of the graph. `await_approval` is fixed: it is the pause itself."""

    commander_parse: Node = stub_commander_parse
    planner_allocate: Node = stub_planner_allocate
    safety_validate: Node = stub_safety_validate
    execute: Node = stub_execute
    commander_report: Node = stub_commander_report


async def await_approval(state: MissionState) -> dict[str, Any]:
    """Pause the run until the operator decides; the decision is the value `interrupt` returns."""
    decision: Decision = interrupt(
        {
            "mission_id": state["mission_id"],
            "plan": state.get("plan"),
            "safety": state.get("safety"),
        }
    )
    return {"decision": decision}


def route_after_approval(state: MissionState) -> str:
    """Execute an approved mission; end a rejected one without running anything."""
    return EXECUTE if state["decision"]["approved"] else END


def build_graph(checkpointer: BaseCheckpointSaver[Any], nodes: GraphNodes | None = None) -> Graph:
    """Wire the nodes and compile the graph with `checkpointer`, which saves every step."""
    nodes = nodes or GraphNodes()
    builder = StateGraph(MissionState)
    builder.add_node(COMMANDER_PARSE, nodes.commander_parse)
    builder.add_node(PLANNER_ALLOCATE, nodes.planner_allocate)
    builder.add_node(SAFETY_VALIDATE, nodes.safety_validate)
    builder.add_node(AWAIT_APPROVAL, await_approval)
    builder.add_node(EXECUTE, nodes.execute)
    builder.add_node(COMMANDER_REPORT, nodes.commander_report)

    builder.add_edge(START, COMMANDER_PARSE)
    builder.add_edge(COMMANDER_PARSE, PLANNER_ALLOCATE)
    builder.add_edge(PLANNER_ALLOCATE, SAFETY_VALIDATE)
    builder.add_edge(SAFETY_VALIDATE, AWAIT_APPROVAL)
    builder.add_conditional_edges(AWAIT_APPROVAL, route_after_approval, [EXECUTE, END])
    builder.add_edge(EXECUTE, COMMANDER_REPORT)
    builder.add_edge(COMMANDER_REPORT, END)
    return builder.compile(checkpointer=checkpointer)
