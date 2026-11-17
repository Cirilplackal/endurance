"""The facts a plan is built and checked from, gathered through MCP tools and nothing else.

Agents reach the outside world only through MCP tools (hard rule 5), so the fleet, the hotspots
and the passes all arrive here as tool results. The facts are kept with the mission so that the
safety step checks the plan against exactly what the planner saw.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool

from app.agents.safety import SatelliteSnapshot
from app.orchestration.errors import MissionFailedError
from app.schemas.geo import BboxTuple
from app.schemas.hotspot import HotspotRead
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteStatus
from app.simulation.pass_finder import Pass

# Minutes of sim time searched for passes; the `find_passes` tool allows at most this.
PLAN_WINDOW_MIN = 1440.0
# The tools the planner needs, in the order it calls them.
TOOL_ORDER = ("get_hotspots", "list_satellites", "find_passes")
# Longest tool error shown to the operator, in characters.
ERROR_CHARS = 200


@dataclass(frozen=True)
class Facts:
    """What the planner knows when it plans, all from MCP tools."""

    # Sim minutes since the sim epoch when the passes were searched from.
    sim_time_min: float
    satellites: list[SatelliteSnapshot]
    passes: list[Pass]
    hotspots: list[HotspotRead]


def _text(content: str | list[str | dict[str, Any]]) -> str:
    """The text of a tool message, whether it is one string or a list of blocks."""
    if isinstance(content, str):
        return content
    parts = [block if isinstance(block, str) else str(block.get("text", "")) for block in content]
    return " ".join(parts).strip()


async def attempt_mcp_tool(
    tool: BaseTool, arguments: dict[str, Any]
) -> tuple[dict[str, Any] | None, str | None]:
    """Call one MCP tool: `(result, None)` if it answered, `(None, message)` if it refused.

    A tool error, such as a capture the backend refuses, comes back as plain text naming the
    problem. A tool that cannot be reached at all raises `MissionFailedError`.
    """
    call = {"type": "tool_call", "id": f"{tool.name}-1", "name": tool.name, "args": arguments}
    try:
        message = await tool.ainvoke(call)
    except Exception as exc:  # noqa: BLE001 - a tool that cannot be reached ends the mission
        raise MissionFailedError(f"The tool {tool.name} failed: {str(exc)[:ERROR_CHARS]}") from exc
    if isinstance(message, ToolMessage) and isinstance(message.artifact, dict):
        structured = message.artifact.get("structured_content")
        if isinstance(structured, dict):
            return structured, None
    text = _text(message.content) if isinstance(message, ToolMessage) else str(message)
    try:
        result = json.loads(text)
    except ValueError:
        return None, text[:ERROR_CHARS]
    if not isinstance(result, dict):
        return None, f"The tool {tool.name} returned something unexpected."
    return result, None


async def call_mcp_tool(tool: BaseTool, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call one MCP tool and return its result as a dict, or raise `MissionFailedError`."""
    result, refusal = await attempt_mcp_tool(tool, arguments)
    if result is None:
        raise MissionFailedError(f"The tool {tool.name} failed: {refusal}")
    return result


def _snapshot(sat: dict[str, Any]) -> SatelliteSnapshot:
    """One satellite from a tool result or from saved facts (both use the same field names)."""
    return SatelliteSnapshot(
        id=sat["id"],
        sensor_type=SensorType(sat["sensor_type"]),
        status=SatelliteStatus(sat["status"]),
        battery_pct=sat["battery_pct"],
        storage_pct=sat["storage_pct"],
    )


def find_tool(tools: Sequence[BaseTool], name: str) -> BaseTool:
    """Return the tool called `name`, or raise `MissionFailedError` if the server lacks it."""
    for tool in tools:
        if tool.name == name:
            return tool
    raise MissionFailedError(f"The MCP server does not offer the tool {name}.")


async def gather_facts(tools: Sequence[BaseTool], region_bbox: BboxTuple) -> Facts:
    """Call `get_hotspots`, `list_satellites` and `find_passes`, in that order, for a region."""
    region = list(region_bbox)
    hotspots = await call_mcp_tool(find_tool(tools, TOOL_ORDER[0]), {"region_bbox": region})
    fleet = await call_mcp_tool(find_tool(tools, TOOL_ORDER[1]), {})
    found = await call_mcp_tool(
        find_tool(tools, TOOL_ORDER[2]), {"region_bbox": region, "window_min": PLAN_WINDOW_MIN}
    )
    return Facts(
        sim_time_min=float(found["sim_time_min"]),
        satellites=[_snapshot(sat) for sat in fleet["satellites"]],
        passes=[Pass(**entry) for entry in found["passes"]],
        hotspots=[HotspotRead.model_validate(entry) for entry in hotspots["hotspots"]],
    )


def facts_to_json(facts: Facts) -> dict[str, Any]:
    """The facts as plain JSON, for the graph state."""
    return {
        "sim_time_min": facts.sim_time_min,
        "satellites": [
            {**asdict(sat), "sensor_type": sat.sensor_type.value, "status": sat.status.value}
            for sat in facts.satellites
        ],
        "passes": [asdict(entry) for entry in facts.passes],
        "hotspots": [hotspot.model_dump(mode="json") for hotspot in facts.hotspots],
    }


def facts_from_json(data: dict[str, Any]) -> Facts:
    """Rebuild `Facts` from `facts_to_json` output."""
    return Facts(
        sim_time_min=data["sim_time_min"],
        satellites=[_snapshot(sat) for sat in data["satellites"]],
        passes=[Pass(**entry) for entry in data["passes"]],
        hotspots=[HotspotRead.model_validate(entry) for entry in data["hotspots"]],
    )
