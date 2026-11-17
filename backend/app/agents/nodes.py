"""The real graph nodes for parse, plan and safety check; execute and report stay stubs.

`build_nodes` closes over the LLM provider and a source of MCP tools, so a test can pass a fake
model and fake tools and the app passes the real ones.
"""

import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain_core.tools import BaseTool

from app.agents.commander import parse_objective
from app.agents.facts import facts_from_json, facts_to_json, gather_facts
from app.agents.planner import plan_mission
from app.agents.safety import validate_plan
from app.llm.provider import LLMProvider
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import GraphNodes
from app.orchestration.state import MissionState
from app.schemas.mission import MissionPlan, MissionSpec

logger = logging.getLogger(__name__)

ToolSource = Callable[[], Awaitable[Sequence[BaseTool]]]


def build_nodes(provider: LLMProvider, tool_source: ToolSource) -> GraphNodes:
    """Nodes that use `provider` for language and the tools from `tool_source` for every fact.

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

    defaults = GraphNodes()
    return GraphNodes(
        commander_parse=commander_parse,
        planner_allocate=planner_allocate,
        safety_validate=safety_validate,
        execute=defaults.execute,
        commander_report=defaults.commander_report,
    )
