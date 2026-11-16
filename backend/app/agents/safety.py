"""Safety check: deterministic rules every plan must pass before an operator sees it.

Pure Python: no LLM, database, network or clock. An LLM is never the only authority for a
safety or resource check, so this is the gate for both the LLM planner and the greedy one.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.schemas.mission import (
    Assignment,
    MissionPlan,
    MissionSpec,
    SafetyIssue,
    SafetyReport,
    SensorType,
)
from app.schemas.satellite import SatelliteStatus
from app.simulation.constants import (
    CAPTURE_BATTERY_COST_PCT,
    CAPTURE_STORAGE_COST_PCT,
    MAX_PCT,
    MIN_BATTERY_PCT,
    PASS_SEARCH_STEP_MIN,
    RECHARGE_PCT_PER_MIN,
)
from app.simulation.pass_finder import Pass

IssueCode = Literal[
    "capability_mismatch", "low_battery", "storage_full", "satellite_unavailable", "no_pass"
]

# Issue codes in the order they are listed for one assignment.
CODE_ORDER: tuple[IssueCode, ...] = (
    "capability_mismatch",
    "satellite_unavailable",
    "no_pass",
    "low_battery",
    "storage_full",
)


@dataclass(frozen=True)
class SatelliteSnapshot:
    """What the check needs to know about a satellite right now."""

    id: int
    sensor_type: SensorType
    status: SatelliteStatus
    # Percent, 0 to 100.
    battery_pct: float
    storage_pct: float


def _has_pass(passes: Sequence[Pass], assignment: Assignment) -> bool:
    """Whether a candidate pass for this satellite and hotspot starts within one step."""
    return any(
        p.satellite_id == assignment.satellite_id
        and p.hotspot_id == assignment.hotspot_id
        and abs(p.start_min - assignment.start_min) <= PASS_SEARCH_STEP_MIN
        for p in passes
    )


def _issue(code: IssueCode, index: int, detail: str) -> SafetyIssue:
    return SafetyIssue(code=code, assignment_index=index, detail=detail)


def _assignment_issues(
    index: int,
    assignment: Assignment,
    spec: MissionSpec,
    fleet: dict[int, SatelliteSnapshot],
    passes: Sequence[Pass],
) -> list[SafetyIssue]:
    """The rules that look at one assignment alone: the satellite, its sensor, and the pass."""
    issues: list[SafetyIssue] = []
    sat = fleet.get(assignment.satellite_id)
    if sat is None:
        detail = f"Satellite {assignment.satellite_id} is not in the fleet."
        issues.append(_issue("satellite_unavailable", index, detail))
    else:
        if sat.status is not SatelliteStatus.AVAILABLE:
            detail = f"Satellite {sat.id} is {sat.status.value}, so it cannot take this assignment."
            issues.append(_issue("satellite_unavailable", index, detail))
        if sat.sensor_type not in spec.required_capabilities:
            wanted = ", ".join(c.value for c in spec.required_capabilities)
            kind = sat.sensor_type.value
            article = "an" if kind[0] in "aeiou" else "a"
            detail = (
                f"Satellite {sat.id} carries {article} {kind} sensor; "
                f"the mission asked for {wanted}."
            )
            issues.append(_issue("capability_mismatch", index, detail))
    if not _has_pass(passes, assignment):
        detail = (
            f"No pass of satellite {assignment.satellite_id} over hotspot "
            f"{assignment.hotspot_id} starts at sim minute {assignment.start_min:.1f}."
        )
        issues.append(_issue("no_pass", index, detail))
    return issues


def _resource_issues(
    sat: SatelliteSnapshot, sequence: list[tuple[int, Assignment]]
) -> list[SafetyIssue]:
    """Walk one satellite's assignments in time order, charging and recharging as it goes."""
    issues: list[SafetyIssue] = []
    battery, storage = sat.battery_pct, sat.storage_pct
    previous_min: float | None = None
    for index, assignment in sorted(sequence, key=lambda item: (item[1].start_min, item[0])):
        if previous_min is not None:
            recharged = RECHARGE_PCT_PER_MIN * (assignment.start_min - previous_min)
            battery = min(MAX_PCT, battery + recharged)
        battery -= CAPTURE_BATTERY_COST_PCT
        storage += CAPTURE_STORAGE_COST_PCT
        previous_min = assignment.start_min
        if battery <= MIN_BATTERY_PCT:
            detail = (
                f"Battery would fall to {battery:.1f}%, "
                f"at or below the {MIN_BATTERY_PCT:g}% minimum."
            )
            issues.append(_issue("low_battery", index, detail))
        if storage > MAX_PCT:
            detail = f"Storage would reach {storage:.0f}%, above {MAX_PCT:g}%."
            issues.append(_issue("storage_full", index, detail))
    return issues


def validate_plan(
    spec: MissionSpec,
    plan: MissionPlan,
    satellites: Sequence[SatelliteSnapshot],
    passes: Sequence[Pass],
) -> SafetyReport:
    """Check every assignment of `plan` and report every problem found, not just the first.

    `passes` are the candidate passes for the mission's region. The report passes only if it
    has no issue. Battery and storage are projected over a satellite's whole sequence, so a
    plan that is fine one capture at a time but not in total is rejected.
    """
    fleet = {sat.id: sat for sat in satellites}
    issues: list[SafetyIssue] = []

    for index, assignment in enumerate(plan.assignments):
        issues.extend(_assignment_issues(index, assignment, spec, fleet, passes))

    by_satellite: dict[int, list[tuple[int, Assignment]]] = defaultdict(list)
    for index, assignment in enumerate(plan.assignments):
        by_satellite[assignment.satellite_id].append((index, assignment))
    for sat_id, sequence in by_satellite.items():
        if sat_id in fleet:
            issues.extend(_resource_issues(fleet[sat_id], sequence))

    issues.sort(key=lambda issue: (issue.assignment_index, CODE_ORDER.index(issue.code)))
    return SafetyReport(passed=not issues, issues=issues)
