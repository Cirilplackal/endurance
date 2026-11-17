"""Planner: choose observations from a short numbered list of candidate passes.

The model only picks pass numbers and writes a reason for each; code turns the numbers into
assignments, so the model never types a satellite ID, a hotspot ID or a time. Every plan is
checked by `validate_plan` before it is returned. A bad reply gets one retry with the problem
stated, then the greedy planner takes over, so a plan with no safe pass is the only way this
fails.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.agents.facts import Facts
from app.agents.greedy_planner import plan_greedy
from app.agents.safety import validate_plan
from app.llm.prompts.planner_choose import PLANNER_CHOOSE_SYSTEM_PROMPT
from app.llm.provider import LLMOutputError, LLMProvider
from app.orchestration.errors import MissionFailedError
from app.schemas.hotspot import HotspotRead
from app.schemas.mission import Assignment, MissionPlan, MissionSpec, SafetyReport
from app.schemas.satellite import SatelliteStatus
from app.simulation.constants import MAX_PLAN_ASSIGNMENTS
from app.simulation.pass_finder import Pass

logger = logging.getLogger(__name__)

# Most candidate passes shown to the model; a small model loses track of a longer list.
MAX_CANDIDATE_PASSES = 30
# Model replies allowed per plan: the first, and one retry with the problem stated.
MAX_ATTEMPTS = 2


class PassPick(BaseModel):
    """One chosen pass: its number in the list and why."""

    pass_number: int
    reason: str = Field(min_length=1)


class PlannerReply(BaseModel):
    """The planner's whole answer: the chosen passes and a one-sentence summary."""

    picks: list[PassPick] = Field(min_length=1)
    summary: str = Field(min_length=1)


@dataclass(frozen=True)
class PlanOutcome:
    """A plan that passed the safety check, and how it came about."""

    plan: MissionPlan
    report: SafetyReport
    # Model replies used: 0 to 2. Zero means the model was never asked or never answered.
    attempts: int
    # Why the greedy plan was used; None when the plan is the model's.
    fallback_reason: str | None


def candidate_passes(spec: MissionSpec, facts: Facts) -> list[Pass]:
    """The passes worth showing the model: usable satellites, strongest fires first.

    Only available satellites carrying a required sensor count. Of each satellite's passes over
    one hotspot only the earliest is kept, so the short list is not spent on repeats.
    """
    usable = {
        sat.id
        for sat in facts.satellites
        if sat.status is SatelliteStatus.AVAILABLE and sat.sensor_type in spec.required_capabilities
    }
    strength = {h.id: (-h.brightness_k, -h.confidence) for h in facts.hotspots}
    earliest: dict[tuple[int, int], Pass] = {}
    for found in sorted(facts.passes, key=lambda p: (p.start_min, p.satellite_id)):
        if found.satellite_id in usable:
            earliest.setdefault((found.satellite_id, found.hotspot_id), found)
    ranked = sorted(
        earliest.values(),
        key=lambda p: (
            strength.get(p.hotspot_id, (0.0, 0.0)),
            p.hotspot_id,
            p.start_min,
            p.satellite_id,
        ),
    )
    return ranked[:MAX_CANDIDATE_PASSES]


def render_prompt(spec: MissionSpec, candidates: Sequence[Pass], facts: Facts) -> str:
    """The user message: the objective, the required sensors and the numbered candidates."""
    by_hotspot: dict[int, HotspotRead] = {h.id: h for h in facts.hotspots}
    lines: list[str] = []
    for number, found in enumerate(candidates, start=1):
        hotspot = by_hotspot.get(found.hotspot_id)
        fire = (
            f"{hotspot.brightness_k:.0f} K, {hotspot.confidence:.0%} confidence" if hotspot else "?"
        )
        starts_in = max(0.0, found.start_min - facts.sim_time_min)
        lines.append(
            f"{number}. satellite {found.satellite_id} ({found.sensor_type}) over hotspot "
            f"{found.hotspot_id} ({fire}), starts in {starts_in:.0f} min, "
            f"lasts {found.end_min - found.start_min:.1f} min"
        )
    sensors = ", ".join(c.value for c in spec.required_capabilities)
    return (
        f"Objective: {spec.objective}\n"
        f"Required sensors: {sensors}\n"
        f"Choose at most {MAX_PLAN_ASSIGNMENTS} passes.\n"
        "Candidate passes:\n" + "\n".join(lines)
    )


def reply_problems(reply: PlannerReply, candidates: Sequence[Pass]) -> list[str]:
    """What is wrong with the picks, in words the model can act on; empty if nothing is."""
    problems: list[str] = []
    numbers = [pick.pass_number for pick in reply.picks]
    unknown = sorted({n for n in numbers if not 1 <= n <= len(candidates)})
    if unknown:
        problems.append(
            f"pass number(s) {', '.join(map(str, unknown))} are not in the list "
            f"(it has 1 to {len(candidates)})"
        )
    repeated = sorted({n for n in numbers if numbers.count(n) > 1})
    if repeated:
        problems.append(f"pass number(s) {', '.join(map(str, repeated))} were chosen twice")
    if len(numbers) > MAX_PLAN_ASSIGNMENTS:
        problems.append(
            f"{len(numbers)} passes were chosen but at most {MAX_PLAN_ASSIGNMENTS} are allowed"
        )
    return problems


def build_plan(reply: PlannerReply, candidates: Sequence[Pass]) -> tuple[MissionPlan, list[int]]:
    """Turn valid picks into a plan in time order, and the pass numbers in that order."""
    chosen = sorted(
        ((candidates[pick.pass_number - 1], pick) for pick in reply.picks),
        key=lambda item: (item[0].start_min, item[0].satellite_id, item[0].hotspot_id),
    )
    assignments = [
        Assignment(
            satellite_id=found.satellite_id,
            hotspot_id=found.hotspot_id,
            start_min=found.start_min,
            reason=pick.reason.strip(),
        )
        for found, pick in chosen
    ]
    plan = MissionPlan(assignments=assignments, summary=reply.summary.strip(), planner="llm")
    return plan, [pick.pass_number for _, pick in chosen]


async def plan_mission(provider: LLMProvider, spec: MissionSpec, facts: Facts) -> PlanOutcome:
    """Plan a mission: the model's plan if it is valid and safe, otherwise the greedy plan.

    Raises `MissionFailedError` if no candidate pass exists or no safe plan can be made at all.
    """
    candidates = candidate_passes(spec, facts)
    if not candidates:
        raise MissionFailedError(
            "No satellite with a required sensor has a pass over a hotspot in this region "
            "within the next 24 hours, so there is nothing to plan."
        )
    base_prompt = render_prompt(spec, candidates, facts)
    prompt = base_prompt
    attempts = 0
    problem = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            reply = await provider.generate_structured(
                system=PLANNER_CHOOSE_SYSTEM_PROMPT, user=prompt, schema=PlannerReply
            )
        except LLMOutputError as exc:
            attempts = attempt
            problem = f"the reply was not valid: {exc}"
        except Exception as exc:  # noqa: BLE001 - an unreachable model means the greedy plan
            logger.warning("planner model unavailable: %s", exc)
            problem = f"the language model could not be reached: {str(exc)[:200]}"
            break
        else:
            attempts = attempt
            problems = reply_problems(reply, candidates)
            if not problems:
                plan, numbers = build_plan(reply, candidates)
                report = validate_plan(spec, plan, facts.satellites, facts.passes)
                if report.passed:
                    return PlanOutcome(plan, report, attempts, None)
                problems = [
                    f"pass {numbers[issue.assignment_index]}: {issue.detail}"
                    for issue in report.issues
                ]
            problem = "; ".join(problems)
        logger.info("planner attempt %d rejected: %s", attempt, problem)
        prompt = f"{base_prompt}\n\nYour previous reply was rejected: {problem}. Reply again."

    plan = plan_greedy(spec, facts.satellites, facts.passes, facts.hotspots)
    report = validate_plan(spec, plan, facts.satellites, facts.passes)
    if not plan.assignments:
        raise MissionFailedError(
            "No safe plan exists: every candidate pass would break a safety rule "
            "(sensor, availability, battery or storage)."
        )
    return PlanOutcome(plan, report, attempts, problem)
