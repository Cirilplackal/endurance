"""The state that flows through the mission graph, and the decision that resumes it.

Everything in it is plain JSON, because LangGraph saves it in the checkpoint after every step.
"""

from typing import Any, TypedDict


class Decision(TypedDict):
    """The operator's answer at the approval pause."""

    approved: bool
    note: str | None


class MissionState(TypedDict, total=False):
    """One mission's progress. A key is absent until the node that fills it has run."""

    mission_id: int
    objective: str
    # [west, south, east, north] in degrees; operator input.
    region_bbox: list[float]
    priority: str
    # MissionSpec, MissionPlan, SafetyReport and the closing report, as JSON.
    spec: dict[str, Any]
    plan: dict[str, Any]
    safety: dict[str, Any]
    report: dict[str, Any]
    # What the planner saw (fleet, hotspots, passes), kept so the safety step checks against it.
    facts: dict[str, Any]
    # What the execute step did: the captures stored and the assignments skipped, with reasons.
    execution: dict[str, Any]
    decision: Decision
    # What the last node did that the audit trail records: the model, how many calls, whether a
    # retry or a fallback was used. Replaced by each node; the runner reads and records it.
    audit: dict[str, Any]
    # A node that returns this stops the mission as failed; a node that raises does the same.
    error: str
