"""Planner evaluation (E4.4): ten objectives on synthetic data, planned by the real model.

Run from `backend/` with Ollama up: `uv run python -m scripts.planner_eval`. It needs no
backend or MCP server: the fleet, the hotspots and the passes are built here from the seed
files and the pass finder, then handed to the same commander and planner the app uses.
Results are recorded in docs/decisions/004-planner.md.
"""

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.agents.commander import parse_objective
from app.agents.facts import PLAN_WINDOW_MIN, Facts
from app.agents.planner import plan_mission
from app.agents.safety import SatelliteSnapshot
from app.core.config import get_settings
from app.geospatial.synthetic import load_synthetic_hotspots
from app.llm.factory import create_llm_provider
from app.llm.provider import LLMProvider
from app.orchestration.errors import MissionFailedError
from app.schemas.geo import BboxTuple
from app.schemas.hotspot import HotspotRead
from app.schemas.satellite import SatelliteStatus
from app.simulation.engine import SatelliteState
from app.simulation.pass_finder import PassSatellite, PassTarget, find_passes
from scripts.seed import load_profiles

# Sim time every scenario starts from, in minutes since the sim epoch; fixed so runs repeat.
START_MIN = 0.0
# Half-height and half-width of a region around its centre, in degrees (as in the frontend).
HALF_LAT_DEG = 6.0
HALF_LON_DEG = 8.0
# Below this many LLM-planned objectives out of 10, the decision note records a change.
PASS_THRESHOLD = 8
# Fixed so the synthetic hotspots are timed the same way on every run.
EVAL_NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


@dataclass(frozen=True)
class Scenario:
    """An objective and the region the operator drew for it."""

    objective: str
    # Centre latitude and longitude, in degrees.
    lat: float
    lon: float


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("Track the active fire fronts in northern California.", 40.0, -122.0),
    Scenario("Check smoke spread and visibility over the Amazon basin fires.", -8.0, -60.0),
    Scenario("Map the burned area left by the fires in Portugal.", 40.2, -8.0),
    Scenario("Detect new hotspots across central Africa this week.", 4.0, 22.0),
    Scenario("Urgent: give me heat, smoke and wind on the fires in Siberia.", 58.0, 105.0),
    Scenario(
        "What are wind and cloud conditions around the fires in south-east Australia?", -37.0, 147.0
    ),
    Scenario("Routine check of fire activity in Kalimantan.", -2.0, 114.0),
    Scenario("Assess fire damage in Alberta through the smoke.", 55.0, -115.0),
    Scenario("Full picture of the Portugal fires: heat, smoke and burned area.", 40.2, -8.0),
    Scenario("Monitor the Amazon fires and report how strong they are.", -8.0, -60.0),
)


def region_of(scenario: Scenario) -> BboxTuple:
    """The scenario's region as [west, south, east, north], in degrees."""
    return (
        scenario.lon - HALF_LON_DEG,
        scenario.lat - HALF_LAT_DEG,
        scenario.lon + HALF_LON_DEG,
        scenario.lat + HALF_LAT_DEG,
    )


def build_facts(data_dir: Path, region: BboxTuple) -> Facts:
    """Facts for `region` from the seed fleet and the synthetic incidents, with no services."""
    profiles = load_profiles(data_dir)
    hotspots = [
        HotspotRead(id=i, **h.model_dump())
        for i, h in enumerate(load_synthetic_hotspots(data_dir, EVAL_NOW, region), start=1)
    ]
    states = {
        p.id: SatelliteState(
            inclination_deg=p.inclination_deg,
            raan_deg=p.raan_deg,
            period_min=p.period_min,
            phase_rad=p.phase_rad,
            footprint_radius_deg=p.footprint_radius_deg,
            battery_pct=100.0,
            storage_pct=0.0,
        )
        for p in profiles
    }
    passes = find_passes(
        [PassSatellite(p.id, p.sensor_type.value, states[p.id]) for p in profiles],
        [PassTarget(h.id, h.lat, h.lon) for h in hotspots],
        START_MIN,
        PLAN_WINDOW_MIN,
    )
    satellites = [
        SatelliteSnapshot(p.id, p.sensor_type, SatelliteStatus.AVAILABLE, 100.0, 0.0)
        for p in profiles
    ]
    return Facts(START_MIN, satellites, passes, hotspots)


@dataclass(frozen=True)
class EvalResult:
    """Outcome of one objective."""

    objective: str
    # "llm", "greedy_fallback", or "failed" when no plan could be made.
    planner: str
    # Whether a plan was made that passed the safety check.
    valid: bool
    latency_s: float
    detail: str


async def run_eval(
    provider: LLMProvider,
    data_dir: Path,
    scenarios: Sequence[Scenario] = SCENARIOS,
    clock: Callable[[], float] = time.perf_counter,
    pause_s: float = 0.0,
) -> list[EvalResult]:
    """Parse and plan each scenario with `provider`; time includes both model calls.

    `pause_s` rests that many seconds between scenarios, so a laptop GPU can cool down.
    """
    results: list[EvalResult] = []
    for index, scenario in enumerate(scenarios):
        if index and pause_s:
            await asyncio.sleep(pause_s)
        region = region_of(scenario)
        started = clock()
        try:
            spec = await parse_objective(provider, scenario.objective, region, "normal")
            outcome = await plan_mission(provider, spec, build_facts(data_dir, region))
        except MissionFailedError as exc:
            results.append(
                EvalResult(scenario.objective, "failed", False, clock() - started, str(exc))
            )
            continue
        detail = f"{len(outcome.plan.assignments)} assignments, {outcome.attempts} replies" + (
            f", fell back: {outcome.fallback_reason}" if outcome.fallback_reason else ""
        )
        results.append(
            EvalResult(
                scenario.objective,
                outcome.plan.planner,
                outcome.report.passed,
                clock() - started,
                detail,
            )
        )
    return results


def format_report(results: Sequence[EvalResult]) -> str:
    """One line per objective, then the valid-plan rate, the LLM rate, fallbacks and latency."""
    lines = [
        f"{r.planner:<15} {'valid' if r.valid else 'NO PLAN':<7} {r.latency_s:6.1f} s  "
        f"{r.objective}\n{'':<26}{r.detail}"
        for r in results
    ]
    total = len(results)
    valid = sum(r.valid for r in results)
    llm = sum(r.planner == "llm" for r in results)
    fallback = sum(r.planner == "greedy_fallback" for r in results)
    average_s = sum(r.latency_s for r in results) / total if total else 0.0
    lines.append(
        f"Valid plans: {valid}/{total}. Planned by the LLM: {llm}/{total}. "
        f"Greedy fallback: {fallback}/{total}. Average latency {average_s:.1f} s."
    )
    return "\n".join(lines)


async def main() -> None:
    """Run the evaluation against the configured provider and print the report."""
    settings = get_settings()
    provider = create_llm_provider(settings)
    print(f"Provider: {provider.name}")
    results = await run_eval(provider, settings.data_dir)
    print(format_report(results))
    llm = sum(r.planner == "llm" for r in results)
    print(
        f"{'OK' if llm >= PASS_THRESHOLD else 'BELOW'} threshold of {PASS_THRESHOLD}/10 by the LLM"
    )


if __name__ == "__main__":
    asyncio.run(main())
