"""Mission schemas shared by the API and the agents. See docs/contracts.md, sections 4 to 6."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.geo import RegionBbox

# How urgent a mission is. It comes from the operator, never from the LLM.
Priority = Literal["low", "normal", "high"]


class SensorType(StrEnum):
    """Sensor carried by a satellite; also the capability a mission can ask for."""

    OPTICAL = "optical"
    RADAR = "radar"
    THERMAL = "thermal"
    WEATHER = "weather"


class MissionStatus(StrEnum):
    """Where a mission is in its lifecycle. Moves are checked by `services/mission_states.py`."""

    DRAFT = "draft"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    EXECUTING = "executing"
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


class MissionSpec(BaseModel):
    """Structured form of an operator's objective, produced by the commander agent."""

    objective: str = Field(min_length=1)
    region_bbox: RegionBbox
    required_capabilities: list[SensorType] = Field(min_length=1)
    priority: Priority = "normal"


class Assignment(BaseModel):
    """One satellite observing one hotspot during a pass."""

    satellite_id: int = Field(gt=0)
    hotspot_id: int = Field(gt=0)
    # Sim time the pass begins, in minutes since the sim epoch.
    start_min: float
    # One sentence saying why this pairing was chosen.
    reason: str


class MissionPlan(BaseModel):
    """The planner's answer: which satellite observes which hotspot, and when."""

    assignments: list[Assignment]
    summary: str
    # Which planner produced it: the LLM, or the deterministic fallback.
    planner: Literal["llm", "greedy_fallback"]


class SafetyIssue(BaseModel):
    """One reason an assignment fails the deterministic safety check."""

    code: Literal[
        "capability_mismatch", "low_battery", "storage_full", "satellite_unavailable", "no_pass"
    ]
    # Position of the offending assignment in `MissionPlan.assignments`.
    assignment_index: int = Field(ge=0)
    detail: str


class SafetyReport(BaseModel):
    """The result of checking a plan; `passed` is false if there is any issue."""

    passed: bool
    issues: list[SafetyIssue]


class MissionCreate(BaseModel):
    """What the operator submits to start a mission."""

    objective: str = Field(min_length=1, max_length=2000)
    region_bbox: RegionBbox
    priority: Priority = "normal"

    @field_validator("objective")
    @classmethod
    def _objective_is_not_blank(cls, objective: str) -> str:
        """Reject an objective that is only whitespace, and trim the rest."""
        trimmed = objective.strip()
        if not trimmed:
            raise ValueError("objective must not be empty")
        return trimmed


class MissionDecision(BaseModel):
    """The operator's answer at the approval pause: body of POST /missions/{id}/decision."""

    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("note")
    @classmethod
    def _blank_note_is_none(cls, note: str | None) -> str | None:
        """Trim the note; a note of only whitespace means no note."""
        return (note.strip() or None) if note is not None else None


class MissionRead(BaseModel):
    """A stored mission as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    objective: str
    status: MissionStatus
    # Copied from the operator's request; the LLM never sets these.
    region_bbox: RegionBbox
    priority: Priority
    spec: MissionSpec | None
    plan: MissionPlan | None
    safety: SafetyReport | None
    report: dict[str, Any] | None
    decision_note: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime
    # The whole fleet and every plan are simulated; the label is part of every response.
    simulated: Literal[True] = True


class MissionList(BaseModel):
    """Response of GET /missions: missions, newest first."""

    missions: list[MissionRead]
