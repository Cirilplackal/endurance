"""Call all five satellite-ops tools against the running stack and print pass or fail for each.

Run from `backend/` with the stack up (`docker compose up --build`):
`uv run python -m scripts.mcp_smoke`. Exits with status 1 if any tool fails.
"""

import asyncio
import logging
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.mcp.client import McpClient, McpError, ToolResult

TOOLS = (
    "list_satellites",
    "get_satellite_status",
    "get_hotspots",
    "find_passes",
    "simulate_observation",
)
# A small region with synthetic incidents (Portugal); with a FIRMS key the call refreshes it.
HOTSPOT_REGION = [-10.0, 38.0, -6.0, 42.5]
# All land: find_passes uses stored hotspots, so any stored fire gives a pass to aim at.
LAND_REGION = [-180.0, -60.0, 180.0, 75.0]
# Minutes to search ahead for a pass.
PASS_WINDOW_MIN = 240


@dataclass(frozen=True)
class SmokeResult:
    """Whether one tool worked, with a one-line detail."""

    tool: str
    passed: bool
    detail: str


def _has(data: dict[str, Any] | None, *keys: str) -> dict[str, Any]:
    """Return `data` if it holds every key, else raise ValueError."""
    if data is None or any(key not in data for key in keys):
        raise ValueError(f"result is missing {', '.join(keys)}")
    return data


async def run_smoke(client: McpClient) -> list[SmokeResult]:
    """Call each of the five tools once, chaining ids from earlier results; never raises."""
    results: list[SmokeResult] = []
    context: dict[str, Any] = {}

    async def check(
        tool: str, call: Callable[[], Awaitable[ToolResult]], verify: Callable[[ToolResult], str]
    ) -> None:
        try:
            result = await call()
            results.append(SmokeResult(tool, True, verify(result)))
        except (McpError, ValueError, KeyError, IndexError) as exc:
            results.append(SmokeResult(tool, False, str(exc) or type(exc).__name__))

    def satellites(result: ToolResult) -> str:
        data = _has(result.data, "satellites", "simulated")
        context["satellite_id"] = data["satellites"][0]["id"]
        return f"{len(data['satellites'])} satellites, simulated={data['simulated']}"

    def status(result: ToolResult) -> str:
        data = _has(result.data, "name", "position")
        at = data["position"]
        return f"{data['name']} at {at['lat_deg']:.1f}, {at['lon_deg']:.1f}"

    def hotspots(result: ToolResult) -> str:
        data = _has(result.data, "hotspots")
        sources = sorted({h["source"] for h in data["hotspots"]}) or ["none in this region"]
        return f"{len(data['hotspots'])} hotspots ({', '.join(sources)})"

    def passes(result: ToolResult) -> str:
        data = _has(result.data, "passes")
        if not data["passes"]:
            raise ValueError("no passes found; are hotspots stored?")
        context["pass"] = data["passes"][0]
        return f"{len(data['passes'])} passes in {data['window_min']:g} minutes"

    def observation(result: ToolResult) -> str:
        data = _has(result.data, "reading", "persisted", "simulated")
        return f"{data['sensor_type']} reading {data['reading']}, persisted={data['persisted']}"

    await check("list_satellites", lambda: client.call_tool("list_satellites"), satellites)
    await check(
        "get_satellite_status",
        lambda: client.call_tool("get_satellite_status", {"satellite_id": context["satellite_id"]}),
        status,
    )
    await check(
        "get_hotspots",
        lambda: client.call_tool("get_hotspots", {"region_bbox": HOTSPOT_REGION}),
        hotspots,
    )
    await check(
        "find_passes",
        lambda: client.call_tool(
            "find_passes", {"region_bbox": LAND_REGION, "window_min": PASS_WINDOW_MIN}
        ),
        passes,
    )
    await check(
        "simulate_observation",
        lambda: client.call_tool(
            "simulate_observation",
            {
                "satellite_id": context["pass"]["satellite_id"],
                "hotspot_id": context["pass"]["hotspot_id"],
                "at_min": context["pass"]["start_min"],
            },
        ),
        observation,
    )
    return results


def format_report(results: list[SmokeResult]) -> str:
    """Return one line per tool and a final "N of 5 passed" line."""
    lines = [f"{'PASS' if r.passed else 'FAIL'}  {r.tool:<22} {r.detail}" for r in results]
    passed = sum(r.passed for r in results)
    lines.append(f"\n{passed} of {len(TOOLS)} passed")
    return "\n".join(lines)


async def main() -> int:
    """Run the smoke test against `MCP_SATELLITE_OPS_URL`; return the process exit code."""
    configure_logging("WARNING")
    logging.getLogger("app.mcp.client").setLevel(logging.WARNING)
    client = McpClient(get_settings().mcp_satellite_ops_url)
    print(f"Smoke test: {client.url}")
    try:
        names = [tool.name for tool in await client.list_tools()]
    except McpError as exc:
        print(f"FAIL  list_tools             {exc}\n\n0 of {len(TOOLS)} passed")
        return 1
    if sorted(names) != sorted(TOOLS):
        print(f"FAIL  list_tools             expected {sorted(TOOLS)}, got {sorted(names)}")
        return 1
    print(f"PASS  list_tools             {len(names)} tools")
    results = await run_smoke(client)
    print(format_report(results))
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
