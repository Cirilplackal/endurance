"""Router for /missions: create a mission, follow it and record the operator decision."""

import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import get_session
from app.core.missions import (
    get_audit_log,
    get_mission_events,
    get_mission_runner,
    get_session_factory,
)
from app.schemas.audit import AuditEventList
from app.schemas.mission import MissionCreate, MissionDecision, MissionList, MissionRead
from app.schemas.observation import ObservationList
from app.services import mission_events as events_service
from app.services import missions
from app.services.audit import AuditLog, list_audit_events
from app.services.mission_events import MissionEvent, MissionEvents
from app.services.mission_runner import MissionRunner
from app.services.observations import list_mission_observations

router = APIRouter(prefix="/missions", tags=["missions"])

Session = Annotated[AsyncSession, Depends(get_session)]
Runner = Annotated[MissionRunner, Depends(get_mission_runner)]

# Seconds a browser waits before it reconnects a dropped stream.
RETRY_MS = 1000


@router.post("", status_code=202)
async def create_mission(payload: MissionCreate, session: Session, runner: Runner) -> MissionRead:
    """Store the mission and start planning in the background; the answer does not wait for it."""
    return MissionRead.model_validate(await missions.create_mission(session, runner, payload))


@router.get("")
async def list_missions(
    session: Session,
    limit: Annotated[int, Query(ge=1, le=missions.MAX_LISTED)] = 50,
) -> MissionList:
    """Return missions, newest first."""
    rows = await missions.list_missions(session, limit)
    return MissionList(missions=[MissionRead.model_validate(row) for row in rows])


@router.get("/{mission_id}")
async def read_mission(mission_id: int, session: Session) -> MissionRead:
    """Return one mission with its spec, plan, safety report, status and error."""
    return MissionRead.model_validate(await missions.get_mission(session, mission_id))


@router.post("/{mission_id}/decision")
async def decide_mission(
    mission_id: int, payload: MissionDecision, session: Session, runner: Runner
) -> MissionRead:
    """Approve or reject a mission awaiting approval; any other state answers 409."""
    mission = await missions.decide_mission(session, runner, mission_id, payload)
    return MissionRead.model_validate(mission)


@router.get("/{mission_id}/observations")
async def read_observations(mission_id: int, session: Session) -> ObservationList:
    """Return the mission captures in time order; empty before it executes, 404 if unknown."""
    await missions.get_mission(session, mission_id)
    return ObservationList(observations=await list_mission_observations(session, mission_id))


@router.get("/{mission_id}/audit")
async def read_audit(
    mission_id: int,
    session: Session,
    audit: Annotated[AuditLog | None, Depends(get_audit_log)],
) -> AuditEventList:
    """Return everything recorded about the mission, in the order it happened; 404 if unknown."""
    await missions.get_mission(session, mission_id)
    if audit is not None:
        # Events recorded a moment ago may still be queued; wait so the answer is complete.
        await audit.flush()
    return AuditEventList(events=await list_audit_events(session, mission_id))


def _encode(event: MissionEvent | None) -> str:
    """One server-sent event, or a heartbeat comment for `None`."""
    if event is None:
        return ": heartbeat\n\n"
    return f"data: {json.dumps(event.as_json(), separators=(',', ':'))}\n\n"


async def _sse(stream: AsyncIterator[MissionEvent | None]) -> AsyncIterator[str]:
    """The text of a server-sent event stream: a retry hint, then each event."""
    yield f"retry: {RETRY_MS}\n\n"
    async for event in stream:
        yield _encode(event)


@router.get("/{mission_id}/events")
async def stream_events(
    mission_id: int,
    events: Annotated[MissionEvents, Depends(get_mission_events)],
    sessions: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    audit: Annotated[AuditLog | None, Depends(get_audit_log)],
) -> StreamingResponse:
    """Stream the mission events: a snapshot of what is stored, then live events.

    A heartbeat comment keeps an idle stream open; it ends when the mission reaches an end state.
    """
    # A short session of its own: a dependency session would stay open for the whole stream.
    async with sessions() as session:
        await missions.get_mission(session, mission_id)
    return StreamingResponse(
        _sse(events_service.follow(mission_id, events, sessions, audit=audit)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
