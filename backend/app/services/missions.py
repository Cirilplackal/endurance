"""Missions as the API sees them: create, list, read and decide.

The graph itself runs in `MissionRunner`; this service stores the row, hands it over, and reads
it back. PostgreSQL is the source of truth, so every answer is read from the row.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import Mission
from app.schemas.mission import MissionCreate, MissionDecision
from app.services.mission_runner import MissionRunner
from app.services.mission_states import InvalidTransitionError

# Missions listed at most; the newest come first.
MAX_LISTED = 200


async def create_mission(
    session: AsyncSession, runner: MissionRunner, payload: MissionCreate
) -> Mission:
    """Store a draft mission, start planning in the background, and return the stored row."""
    mission = Mission(
        objective=payload.objective,
        region_bbox=list(payload.region_bbox),
        priority=payload.priority,
    )
    session.add(mission)
    await session.commit()
    await runner.start(mission.id)
    # Planning has begun, so the row has moved on from draft; read it fresh.
    return await get_mission(session, mission.id)


async def list_missions(session: AsyncSession, limit: int = MAX_LISTED) -> list[Mission]:
    """Return up to `limit` missions, newest first."""
    result = await session.execute(
        select(Mission).order_by(Mission.created_at.desc(), Mission.id.desc()).limit(limit)
    )
    return list(result.scalars())


async def get_mission(session: AsyncSession, mission_id: int) -> Mission:
    """Return one mission as it is stored now, or raise `NotFoundError`."""
    # The runner changes the row from its own sessions, so skip anything cached here.
    result = await session.execute(
        select(Mission).where(Mission.id == mission_id).execution_options(populate_existing=True)
    )
    mission = result.scalar_one_or_none()
    if mission is None:
        raise NotFoundError(f"Mission {mission_id} does not exist.")
    return mission


async def decide_mission(
    session: AsyncSession, runner: MissionRunner, mission_id: int, payload: MissionDecision
) -> Mission:
    """Record the operator's decision; only a mission awaiting approval accepts one."""
    try:
        await runner.resume(mission_id, payload.decision, payload.note)
    except InvalidTransitionError as exc:
        raise AppError(
            "invalid_transition",
            f"Mission {mission_id} is {exc.current.value}; only a mission awaiting approval "
            "can be approved or rejected.",
            status_code=409,
        ) from exc
    return await get_mission(session, mission_id)
