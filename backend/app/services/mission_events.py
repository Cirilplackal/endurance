"""Mission events: what happens to a mission, as it happens, for the page that follows it.

An in-process publish and subscribe channel per mission. The runner publishes status changes and
agent steps, the MCP client reports tool calls, and a stored capture publishes itself. A client
that connects gets a snapshot of what the database already holds, then the live events, without
repeating one. Event types and their data are in docs/contracts.md, section 8.
"""

import asyncio
from collections.abc import AsyncGenerator, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import NotFoundError
from app.mcp.client import CallRecord
from app.models import Mission
from app.schemas.audit import AuditEventRead, AuditKind
from app.schemas.mission import MissionStatus, SafetyReport
from app.schemas.observation import ObservationRead
from app.services import observations
from app.services.audit import AuditLog, list_audit_events
from app.services.mission_states import is_terminal

EventType = Literal[
    "status_changed",
    "agent_step",
    "tool_call",
    "plan_ready",
    "awaiting_approval",
    "capture",
    "report_ready",
    "error",
]

# Seconds between heartbeat comments on an idle stream.
HEARTBEAT_S = 15.0

# The mission whose graph the current task is running, so a tool call can be tied to it.
current_mission_id: ContextVar[int | None] = ContextVar("current_mission_id", default=None)


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class MissionEvent:
    """One event: its type, its data and when it happened (UTC)."""

    type: EventType
    data: dict[str, Any]
    at: datetime = field(default_factory=_now)

    @property
    def key(self) -> str | None:
        """What the event says happened, for dropping a live event the snapshot already held.

        Agent steps and tool calls have no stored identity of their own, so they are told apart by
        the time they happened, which the live event and its audit row share.
        """
        if self.type == "status_changed":
            return f"status:{self.data['status']}"
        if self.type == "capture":
            return f"capture:{self.data['observation']['id']}"
        if self.type == "agent_step":
            return f"step:{self.at.isoformat()}:{self.data['step']}"
        if self.type == "tool_call":
            return f"tool:{self.at.isoformat()}:{self.data['tool']}"
        if self.type in ("plan_ready", "awaiting_approval", "report_ready", "error"):
            return self.type
        return None

    @property
    def ends_the_stream(self) -> bool:
        """Whether this event says the mission reached an end state."""
        return self.type == "status_changed" and is_terminal(MissionStatus(self.data["status"]))

    def as_json(self) -> dict[str, Any]:
        """The event as sent on the wire: `{ type, at, data }`."""
        return {"type": self.type, "at": self.at.isoformat(), "data": self.data}


class MissionEvents:
    """The channel: `publish` to a mission, `subscribe` to receive what is published after."""

    def __init__(self, audit: AuditLog | None = None) -> None:
        self._queues: dict[int, set[asyncio.Queue[MissionEvent]]] = {}
        # Tool calls are recorded here too, because this is where they are tied to a mission.
        self.audit = audit

    def publish(
        self,
        mission_id: int,
        event_type: EventType,
        data: dict[str, Any],
        at: datetime | None = None,
    ) -> None:
        """Send an event to every client following `mission_id`. Never blocks."""
        event = MissionEvent(event_type, data) if at is None else MissionEvent(event_type, data, at)
        for queue in self._queues.get(mission_id, ()):
            queue.put_nowait(event)

    @contextmanager
    def subscribe(self, mission_id: int) -> Iterator[asyncio.Queue[MissionEvent]]:
        """A queue of the events published to `mission_id` while the block runs."""
        queue: asyncio.Queue[MissionEvent] = asyncio.Queue()
        self._queues.setdefault(mission_id, set()).add(queue)
        try:
            yield queue
        finally:
            subscribers = self._queues[mission_id]
            subscribers.discard(queue)
            if not subscribers:
                del self._queues[mission_id]

    def subscribers(self, mission_id: int) -> int:
        """How many clients follow `mission_id` now."""
        return len(self._queues.get(mission_id, ()))

    def record_tool_call(self, record: CallRecord) -> None:
        """Publish and audit an MCP call as a `tool_call` of the mission the task is running."""
        mission_id = current_mission_id.get()
        if mission_id is None:
            return
        data = {
            "tool": record.tool,
            "arguments": record.arguments,
            "duration_ms": round(record.duration_ms, 1),
            "outcome": record.outcome,
        }
        at: datetime | None = None
        if self.audit is not None:
            at = self.audit.record(
                mission_id,
                AuditKind.TOOL_CALL,
                record.tool,
                f"{record.tool}: {record.outcome} ({data['duration_ms']} ms)",
                {**data, "attempts": record.attempts, "detail": record.detail},
            )
        self.publish(mission_id, "tool_call", data, at)


# Placed between two audit events to keep a derived event before the one it precedes.
_EPSILON = timedelta(microseconds=1)


def _from_audit(event: AuditEventRead) -> MissionEvent | None:
    """An audit event as the stream event of the same happening, or None if it has no twin.

    Decisions and skipped captures are audited but are not stream events.
    """
    p = event.payload
    if event.kind is AuditKind.STATE_CHANGE:
        return MissionEvent(
            "status_changed", {"status": p["to"], "previous": p["from"]}, event.created_at
        )
    if event.kind is AuditKind.AGENT_STEP:
        data = {
            "agent": event.actor,
            "step": p["step"],
            "summary": p.get("summary", event.summary),
            "duration_ms": p["duration_ms"],
        }
        return MissionEvent("agent_step", data, event.created_at)
    if event.kind is AuditKind.TOOL_CALL:
        data = {
            "tool": event.actor,
            "arguments": p["arguments"],
            "duration_ms": p["duration_ms"],
            "outcome": p["outcome"],
        }
        return MissionEvent("tool_call", data, event.created_at)
    if event.kind is AuditKind.ERROR and p.get("scope") == "mission":
        return MissionEvent("error", {"message": event.summary}, event.created_at)
    return None


def snapshot_events(
    mission: Mission,
    captures: Sequence[ObservationRead],
    audit: Sequence[AuditEventRead] = (),
) -> list[MissionEvent]:
    """What has happened to `mission`, as events in order, the current status last.

    The steps, tool calls, status changes and failure come from the audit trail; the plan, the
    captures and the report come from the mission and observation rows and are placed by time
    (the plan and the wait just before the status change to `awaiting_approval`, the report just
    before the one to `completed`). A mission from before the audit trail has only the rows.
    """
    events = [e for e in (_from_audit(a) for a in audit) if e is not None]

    def changed_at(status: MissionStatus) -> datetime | None:
        return next(
            (
                e.at
                for e in events
                if e.type == "status_changed" and e.data["status"] == status.value
            ),
            None,
        )

    waiting_at = changed_at(MissionStatus.AWAITING_APPROVAL)
    if mission.plan is not None and mission.safety is not None:
        safety = SafetyReport.model_validate(mission.safety).model_dump()
        at = waiting_at - 2 * _EPSILON if waiting_at else mission.updated_at
        events.append(MissionEvent("plan_ready", {"plan": mission.plan, "safety": safety}, at))
    if waiting_at or mission.status is MissionStatus.AWAITING_APPROVAL:
        count = len((mission.plan or {}).get("assignments", []))
        at = waiting_at - _EPSILON if waiting_at else mission.updated_at
        events.append(MissionEvent("awaiting_approval", {"assignments": count}, at))
    events.extend(
        MissionEvent("capture", {"observation": c.model_dump(mode="json")}, c.created_at)
        for c in captures
    )
    if mission.report is not None:
        done_at = changed_at(MissionStatus.COMPLETED)
        at = done_at - _EPSILON if done_at else mission.updated_at
        events.append(MissionEvent("report_ready", {"report": mission.report}, at))
    if (
        mission.status is MissionStatus.FAILED
        and mission.error
        and not any(e.type == "error" for e in events)
    ):
        events.append(MissionEvent("error", {"message": mission.error}, mission.updated_at))

    # Python's sort is stable, so events with the same time keep the order they were added in.
    events.sort(key=lambda e: e.at)
    if not any(
        e.type == "status_changed" and e.data["status"] == mission.status.value for e in events
    ):
        # No audit row for the current status (an older mission, or a write that failed).
        events.append(
            MissionEvent("status_changed", {"status": mission.status.value}, mission.updated_at)
        )
    # The stream ends on the status event, so the current one must be last.
    current = next(
        e
        for e in reversed(events)
        if e.type == "status_changed" and e.data["status"] == mission.status.value
    )
    events.remove(current)
    events.append(current)
    return events


async def _load_mission(session: AsyncSession, mission_id: int) -> Mission:
    """The mission as stored now, or `NotFoundError`. Read here because the missions service
    imports the runner, which imports this module."""
    result = await session.execute(
        select(Mission).where(Mission.id == mission_id).execution_options(populate_existing=True)
    )
    mission = result.scalar_one_or_none()
    if mission is None:
        raise NotFoundError(f"Mission {mission_id} does not exist.")
    return mission


async def follow(
    mission_id: int,
    events: MissionEvents,
    sessions: async_sessionmaker[AsyncSession],
    heartbeat_s: float = HEARTBEAT_S,
    audit: AuditLog | None = None,
) -> AsyncGenerator[MissionEvent | None]:
    """The events of a mission: the snapshot, then live events; `None` is a heartbeat.

    Ends after the event that says the mission reached an end state, or right after the snapshot
    if it already had. Raises `NotFoundError` before sending anything for an unknown mission.
    """
    # 1. Subscribe first, so nothing published while the snapshot is read is lost.
    with events.subscribe(mission_id) as queue:
        # Events already recorded but not yet written would be in neither the snapshot nor the
        # live events, so wait for the audit queue first.
        if audit is not None:
            await audit.flush()
        async with sessions() as session:
            mission = await _load_mission(session, mission_id)
            captures = await observations.list_mission_observations(session, mission_id)
            trail = await list_audit_events(session, mission_id)
        initial = snapshot_events(mission, captures, trail)
        # 2. The snapshot, then the live events it did not already contain.
        seen = {event.key for event in initial if event.key is not None}
        for event in initial:
            yield event
        if is_terminal(mission.status):
            return
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), heartbeat_s)
            except TimeoutError:
                yield None
                continue
            if event.key is not None and event.key in seen:
                continue
            yield event
            if event.ends_the_stream:
                return
