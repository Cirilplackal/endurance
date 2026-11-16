"""Greedy fallback planner: a rule-based plan used when the LLM planner is unavailable or unsafe.

Pure and deterministic. For each hotspot, strongest first, and each required capability, it
takes the earliest pass that keeps the whole plan valid, and stops at `MAX_PLAN_ASSIGNMENTS`.
Every plan it returns passes `validate_plan`, because each step is checked with it.
"""

from collections.abc import Sequence

from app.agents.safety import SatelliteSnapshot, validate_plan
from app.schemas.hotspot import HotspotRead
from app.schemas.mission import Assignment, MissionPlan, MissionSpec
from app.simulation.constants import MAX_PLAN_ASSIGNMENTS
from app.simulation.pass_finder import Pass

NOTHING_TO_DO = "No usable pass for the requested sensors, so nothing is planned."


def _plan(assignments: list[Assignment], summary: str) -> MissionPlan:
    return MissionPlan(assignments=assignments, summary=summary, planner="greedy_fallback")


def plan_greedy(
    spec: MissionSpec,
    satellites: Sequence[SatelliteSnapshot],
    passes: Sequence[Pass],
    hotspots: Sequence[HotspotRead],
) -> MissionPlan:
    """Return the greedy plan for `spec`; an empty plan if nothing usable exists. Never raises."""
    # 1. Strongest hotspots first; ties broken by confidence, then ID, so the order is fixed.
    ranked = sorted(hotspots, key=lambda h: (-h.brightness_k, -h.confidence, h.id))
    # The same capability asked for twice is planned once.
    capabilities = list(dict.fromkeys(spec.required_capabilities))

    assignments: list[Assignment] = []
    for hotspot in ranked:
        for capability in capabilities:
            if len(assignments) >= MAX_PLAN_ASSIGNMENTS:
                break
            # 2. Earliest pass first; the satellite ID only breaks ties.
            candidates = sorted(
                (
                    p
                    for p in passes
                    if p.hotspot_id == hotspot.id and p.sensor_type == capability.value
                ),
                key=lambda p: (p.start_min, p.satellite_id),
            )
            for candidate in candidates:
                trial = Assignment(
                    satellite_id=candidate.satellite_id,
                    hotspot_id=hotspot.id,
                    start_min=candidate.start_min,
                    reason=(
                        f"Earliest {capability.value} pass over hotspot {hotspot.id} "
                        f"({hotspot.brightness_k:.0f} K, {hotspot.confidence:.0%} confidence) "
                        f"at sim minute {candidate.start_min:.1f}."
                    ),
                )
                # 3. Keep it only if the plan as a whole stays valid.
                draft = _plan([*assignments, trial], "")
                if validate_plan(spec, draft, satellites, passes).passed:
                    assignments.append(trial)
                    break

    if not assignments:
        return _plan([], NOTHING_TO_DO)
    targets = len({a.hotspot_id for a in assignments})
    return _plan(
        assignments,
        f"{len(assignments)} observations of {targets} hotspots, strongest first, "
        "each on the earliest safe pass.",
    )
