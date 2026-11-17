"""Router for /missions: create a mission, follow it and record the operator's decision."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.missions import get_mission_runner
from app.schemas.mission import MissionCreate, MissionDecision, MissionList, MissionRead
from app.services import missions
from app.services.mission_runner import MissionRunner

router = APIRouter(prefix="/missions", tags=["missions"])

Session = Annotated[AsyncSession, Depends(get_session)]
Runner = Annotated[MissionRunner, Depends(get_mission_runner)]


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
