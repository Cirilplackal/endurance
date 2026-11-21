"""Audit trail schemas: what is recorded about a mission, and how the API returns it.

See docs/contracts.md, sections 4 and 6.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditKind(StrEnum):
    """What an audit event records."""

    AGENT_STEP = "agent_step"
    TOOL_CALL = "tool_call"
    HUMAN_DECISION = "human_decision"
    STATE_CHANGE = "state_change"
    ERROR = "error"


class AuditEventRead(BaseModel):
    """One recorded event of a mission."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    mission_id: int
    kind: AuditKind
    # The agent, the tool, `operator` for a decision, or `system` for the runner itself.
    actor: str
    summary: str
    # Details that depend on the kind; see docs/contracts.md, section 4.
    payload: dict[str, Any]
    # UTC time the event happened.
    created_at: datetime


class AuditEventList(BaseModel):
    """Response of GET /missions/{id}/audit: events in the order they happened."""

    events: list[AuditEventRead]
