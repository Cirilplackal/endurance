"""The real graph nodes: parse, plan, safety check, execute and report.

`build_nodes` closes over the LLM provider and a source of MCP tools, so a test can pass a fake
model and fake tools and the app passes the real ones.
"""

import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain_core.tools import BaseTool

from app.agents.commander import parse_objective
from app.agents.facts import (
    attempt_mcp_tool,
    facts_from_json,
    facts_to_json,
    find_tool,
    gather_facts,
)
from app.agents.planner import plan_mission
from app.agents.report import ReportRecords, write_report
from app.agents.safety import validate_plan
from app.llm.provider import LLMProvider
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import GraphNodes
from app.orchestration.state import MissionState
from app.schemas.mission import MissionPlan, MissionSpec

logger = logging.getLogger(__name__)

ToolSource = Callable[[], Awaitable[Sequence[BaseTool]]]
# Loads a mission's stored captures for its report; the app passes the database-backed one.
RecordSource = Callable[[int], Awaitable[ReportRecords]]


def planned_arguments(planned: dict[str, Any]) -> dict[str, Any]:
    """The `simulate_observation` arguments for one planned capture."""
    return {
        "satellite_id": planned["satellite_id"],
        "hotspot_id": planned["hotspot_id"],
        "at_min": planned["start_min"],
    }


def build_nodes(
    provider: LLMProvider, tool_source: ToolSource, record_source: RecordSource | None = None
) -> GraphNodes:
    """Nodes that use `provider` for language and the tools from `tool_source` for every fact.

    `record_source` gives the report the mission's stored captures. Without it the report node
    stays the stub, which is only for tests that do not build reports.

    `tool_source` is called when a plan needs facts, not when the app starts, so the app runs
    while the MCP server is down; the tools are kept once they have loaded.
    """
    loaded: list[Sequence[BaseTool]] = []

    async def tools() -> Sequence[BaseTool]:
        if not loaded:
            try:
                loaded.append(await tool_source())
            except Exception as exc:  # noqa: BLE001 - an unreachable server ends the mission
                raise MissionFailedError(
                    f"The MCP server could not be reached: {str(exc)[:200]}"
                ) from exc
        return loaded[0]

    async def commander_parse(state: MissionState) -> dict[str, Any]:
        spec = await parse_objective(
            provider,
            state["objective"],
            tuple(state["region_bbox"]),  # type: ignore[arg-type]
            state["priority"],  # type: ignore[arg-type]
        )
        return {"spec": spec.model_dump(mode="json")}

    async def planner_allocate(state: MissionState) -> dict[str, Any]:
        spec = MissionSpec.model_validate(state["spec"])
        facts = await gather_facts(await tools(), spec.region_bbox)
        outcome = await plan_mission(provider, spec, facts)
        logger.info(
            "mission %s planned by %s after %d model replies",
            state["mission_id"],
            outcome.plan.planner,
            outcome.attempts,
        )
        return {"plan": outcome.plan.model_dump(mode="json"), "facts": facts_to_json(facts)}

    async def safety_validate(state: MissionState) -> dict[str, Any]:
        spec = MissionSpec.model_validate(state["spec"])
        plan = MissionPlan.model_validate(state["plan"])
        facts = facts_from_json(state["facts"])
        report = validate_plan(spec, plan, facts.satellites, facts.passes)
        if not report.passed:
            # The planner never returns such a plan; this is the gate if that ever changes.
            raise MissionFailedError(
                "The plan failed the safety check: "
                + "; ".join(issue.detail for issue in report.issues)
            )
        return {"safety": report.model_dump(mode="json")}

    async def execute(state: MissionState) -> dict[str, Any]:
        plan = MissionPlan.model_validate(state["plan"])
        tool = find_tool(await tools(), "simulate_observation")
        captured: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        # Time order; each capture is recorded at its planned sim time, without waiting for it.
        for assignment in sorted(
            plan.assignments, key=lambda a: (a.start_min, a.satellite_id, a.hotspot_id)
        ):
            planned = {
                "satellite_id": assignment.satellite_id,
                "hotspot_id": assignment.hotspot_id,
                "start_min": assignment.start_min,
            }
            result, refusal = await attempt_mcp_tool(
                tool, {**planned_arguments(planned), "mission_id": state["mission_id"]}
            )
            if result is None or result.get("persisted") is not True:
                skipped.append({**planned, "reason": refusal or "The capture was not stored."})
                continue
            captured.append({**planned, "observation_id": result.get("observation_id")})
        if not captured:
            raise MissionFailedError(
                f"No capture succeeded, so the mission has no observations. {skipped[0]['reason']}"
            )
        return {"execution": {"captured": captured, "skipped": skipped}}

    async def commander_report(state: MissionState) -> dict[str, Any]:
        assert record_source is not None  # only built when there is one
        plan = MissionPlan.model_validate(state["plan"])
        facts = facts_from_json(state["facts"])
        records = await record_source(state["mission_id"])
        report = await write_report(
            provider,
            plan,
            state.get("execution") or {},
            records,
            facts.hotspots,
            {satellite.id: satellite.sensor_type for satellite in facts.satellites},
        )
        return {"report": report.model_dump(mode="json")}

    defaults = GraphNodes()
    return GraphNodes(
        commander_parse=commander_parse,
        planner_allocate=planner_allocate,
        safety_validate=safety_validate,
        execute=execute,
        commander_report=commander_report if record_source else defaults.commander_report,
    )
