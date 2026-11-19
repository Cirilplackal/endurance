"""Commander, report step: facts in Python, words from the model, and a template if it fails.

The facts section holds every figure. It is built from the plan, the execution result and the
stored captures without a model. The model then writes a short summary and follow-ups from those
facts only; a reply that contains a number the facts do not contain is rejected, so no figure in
the report can come from the model. If the model cannot be used, a plain template is written and
the report says why. The agent modules import no database: the stored captures arrive as plain
data from the caller.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.llm.prompts.report_narrative import REPORT_NARRATIVE_SYSTEM_PROMPT
from app.llm.provider import LLMOutputError, LLMProvider
from app.schemas.hotspot import HotspotRead, HotspotSource
from app.schemas.mission import MissionPlan, SensorType
from app.schemas.observation import ObservationRead
from app.schemas.report import (
    CaptureFact,
    MissionReport,
    NarrativeReply,
    ReportFacts,
    ReportNarrative,
    SatelliteFact,
    SkippedFact,
    TargetFact,
)

# A target below this combined confidence gets a "observe again" follow-up in the template.
LOW_CONFIDENCE = 0.5
# Most follow-ups the template writes.
MAX_FOLLOW_UPS = 3
# Replies the model gets: the first, and one more with the problem stated.
MODEL_ATTEMPTS = 2

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
# The prefix the MCP adapter puts before a refusal; the operator needs only what follows.
_TOOL_PREFIX = re.compile(r"^Error executing tool \w+:\s*")


@dataclass(frozen=True)
class ReportRecords:
    """What the report needs from storage: the mission's captures and the satellites' callsigns."""

    observations: Sequence[ObservationRead]
    callsigns: Mapping[int, str]


def combine_confidence(detection: float, captures: Sequence[float]) -> float:
    """How sure a hotspot is burning, from 0 to 1, rounded to 3 decimals.

    Each source is treated as independent evidence that the fire is there, and the chance that
    all of them are wrong is the product of their chances of being wrong:

        confidence = 1 - (1 - detection) * (1 - capture_1) * (1 - capture_2) * ...

    With no capture the result is the detection confidence. A capture can only raise it, never
    lower it, and the order of the captures does not matter. Inputs outside 0 to 1 are clamped.
    """
    wrong = 1.0 - min(1.0, max(0.0, detection))
    for confidence in captures:
        wrong *= 1.0 - min(1.0, max(0.0, confidence))
    return round(1.0 - wrong, 3)


def percent(confidence: float) -> int:
    """A confidence from 0 to 1 as a whole percent."""
    return round(confidence * 100)


def _target_fact(hotspot: HotspotRead, captures: Sequence[ObservationRead]) -> TargetFact:
    """One target with its combined confidence."""
    real = hotspot.source is HotspotSource.FIRMS
    sensors: list[SensorType] = list(dict.fromkeys(c.sensor_type for c in captures))
    return TargetFact(
        hotspot_id=hotspot.id,
        lat=hotspot.lat,
        lon=hotspot.lon,
        source=hotspot.source.value,
        retrieved_at=hotspot.retrieved_at.isoformat(),
        detection_confidence=hotspot.confidence,
        captures=len(captures),
        sensors=sensors,
        confidence=combine_confidence(hotspot.confidence, [c.confidence for c in captures]),
        provenance="real" if real else "simulated",
        confidence_provenance="simulated" if captures or not real else "real",
    )


def build_report_facts(
    plan: MissionPlan,
    execution: Mapping[str, Any],
    records: ReportRecords,
    hotspots: Sequence[HotspotRead],
    sensors: Mapping[int, SensorType],
) -> ReportFacts:
    """Assemble every figure of the report from stored data. No model is involved.

    `execution` is the execute step's result (`captured` and `skipped` lists); `sensors` gives the
    sensor of each satellite the plan used.
    """
    by_hotspot = {h.id: h for h in hotspots}
    captures_of: dict[int, list[ObservationRead]] = {}
    for capture in records.observations:
        captures_of.setdefault(capture.hotspot_id, []).append(capture)

    def callsign(satellite_id: int) -> str:
        return records.callsigns.get(satellite_id, f"SAT {satellite_id}")

    skipped = [
        SkippedFact(
            satellite_id=item["satellite_id"],
            callsign=callsign(item["satellite_id"]),
            hotspot_id=item["hotspot_id"],
            start_min=item["start_min"],
            reason=_TOOL_PREFIX.sub("", str(item.get("reason", ""))),
        )
        for item in execution.get("skipped", [])
    ]

    # Plan order, each hotspot and each satellite once.
    target_ids = list(dict.fromkeys(a.hotspot_id for a in plan.assignments))
    satellite_ids = list(dict.fromkeys(a.satellite_id for a in plan.assignments))
    return ReportFacts(
        planned=len(plan.assignments),
        captured=len(records.observations),
        skipped_count=len(skipped),
        targets=[
            _target_fact(by_hotspot[i], captures_of.get(i, []))
            for i in target_ids
            if i in by_hotspot
        ],
        satellites=[
            SatelliteFact(
                satellite_id=i,
                callsign=callsign(i),
                sensor_type=sensors[i],
                captures=sum(1 for c in records.observations if c.satellite_id == i),
                skipped=sum(1 for s in skipped if s.satellite_id == i),
            )
            for i in satellite_ids
            if i in sensors
        ],
        captures=[
            CaptureFact(
                observation_id=c.id,
                hotspot_id=c.hotspot_id,
                callsign=c.callsign,
                sensor_type=c.sensor_type,
                captured_at_min=c.captured_at_min,
                confidence=c.confidence,
            )
            for c in records.observations
        ],
        skipped=skipped,
    )


def result_line(facts: ReportFacts) -> str:
    """The one-line result, for example `2 of 3 planned captures stored; 1 skipped.`"""
    return (
        f"{facts.captured} of {facts.planned} planned captures stored; "
        f"{facts.skipped_count} skipped."
    )


def render_facts(facts: ReportFacts) -> str:
    """The facts as plain text for the model. Every figure the model may use is in this text."""
    lines = [f"Result: {result_line(facts)}", "Targets:"]
    for t in facts.targets:
        sensors = ", ".join(t.sensors) or "none"
        lines.append(
            f"- Hotspot {t.hotspot_id} at {t.lat:.2f}, {t.lon:.2f} ({t.source}): detection "
            f"confidence {percent(t.detection_confidence)}%, {t.captures} captures ({sensors}), "
            f"combined confidence {percent(t.confidence)}%"
        )
    lines.append("Satellites:")
    for s in facts.satellites:
        lines.append(
            f"- {s.callsign} ({s.sensor_type}): {s.captures} captures, {s.skipped} skipped"
        )
    lines.append("Skipped captures:")
    for k in facts.skipped:
        lines.append(f"- {k.callsign} on hotspot {k.hotspot_id}: {k.reason}")
    if not facts.skipped:
        lines.append("- none")
    return "\n".join(lines)


def numbers_in(text: str) -> set[float]:
    """Every number written in `text`, as values, so `42.40` and `42.4` are the same number."""
    return {float(token) for token in _NUMBER.findall(text)}


def unsupported_numbers(narrative: str, facts_text: str) -> list[float]:
    """The numbers in `narrative` that are not in `facts_text`, sorted."""
    return sorted(numbers_in(narrative) - numbers_in(facts_text))


def template_narrative(facts: ReportFacts, reason: str) -> ReportNarrative:
    """A plain, fixed-wording narrative from the facts, used when the model cannot be."""
    summary = result_line(facts)
    if facts.targets:
        best = max(facts.targets, key=lambda t: (t.confidence, -t.hotspot_id))
        summary += (
            f" The most certain target is hotspot {best.hotspot_id} at {percent(best.confidence)}%."
        )
    follow_ups: list[str] = []
    if facts.skipped_count:
        follow_ups.append(
            f"Re-plan the {facts.skipped_count} skipped captures once the reasons listed "
            "have cleared."
        )
    for target in sorted(facts.targets, key=lambda t: (t.confidence, t.hotspot_id)):
        if target.confidence < LOW_CONFIDENCE:
            follow_ups.append(
                f"Observe hotspot {target.hotspot_id} again: its confidence is "
                f"{percent(target.confidence)}%."
            )
    return ReportNarrative(
        summary=summary,
        follow_ups=follow_ups[:MAX_FOLLOW_UPS],
        source="template",
        fallback_reason=reason,
    )


async def write_narrative(provider: LLMProvider, facts: ReportFacts) -> ReportNarrative:
    """Ask the model for the summary and follow-ups; fall back to the template, saying why.

    A reply is rejected, and the model gets one more try with the problem stated, if it is not
    valid for the schema or contains a number that is not in the facts.
    """
    facts_text = render_facts(facts)
    user = f"Facts of the mission:\n{facts_text}"
    problem = ""
    for _ in range(MODEL_ATTEMPTS):
        prompt = (
            user
            if not problem
            else f"{user}\n\nYour previous reply was rejected: {problem}. Reply again."
        )
        try:
            reply = await provider.generate_structured(
                system=REPORT_NARRATIVE_SYSTEM_PROMPT, user=prompt, schema=NarrativeReply
            )
        except LLMOutputError as exc:
            problem = str(exc)[:200]
            continue
        except Exception as exc:  # noqa: BLE001 - an unreachable model is a reason, not a failure
            return template_narrative(
                facts, f"The language model could not be reached: {str(exc)[:200]}"
            )
        written = " ".join([reply.summary, *reply.follow_ups])
        extra = unsupported_numbers(written, facts_text)
        if extra:
            problem = "it contains numbers that are not in the facts: " + ", ".join(
                f"{n:g}" for n in extra
            )
            continue
        return ReportNarrative(
            summary=reply.summary,
            follow_ups=reply.follow_ups,
            source="llm",
            model=provider.name,
        )
    return template_narrative(facts, f"The language model's reply was not usable: {problem}")


async def write_report(
    provider: LLMProvider,
    plan: MissionPlan,
    execution: Mapping[str, Any],
    records: ReportRecords,
    hotspots: Sequence[HotspotRead],
    sensors: Mapping[int, SensorType],
) -> MissionReport:
    """The whole report: the facts from storage and the narrative written from them."""
    facts = build_report_facts(plan, execution, records, hotspots, sensors)
    narrative = await write_narrative(provider, facts)
    return MissionReport(
        summary=narrative.summary,
        observations=facts.captured,
        skipped=facts.skipped_count,
        facts=facts,
        narrative=narrative,
    )
