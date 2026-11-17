"""Tasking: a satellite is `tasked` while an approved mission executes, and `available` after.

The planner and the safety check refuse a tasked satellite, so two missions cannot book the
same one. A satellite is released only when no other executing mission still plans to use it.
"""

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Mission, Satellite
from app.schemas.mission import MissionStatus
from app.schemas.satellite import SatelliteStatus


def planned_satellite_ids(plan: dict[str, Any] | None) -> set[int]:
    """The satellites a stored plan assigns."""
    if not plan:
        return set()
    return {assignment["satellite_id"] for assignment in plan.get("assignments", [])}


async def task_satellites(session: AsyncSession, satellite_ids: set[int]) -> None:
    """Mark the available satellites among `satellite_ids` as tasked; the others are left alone."""
    if not satellite_ids:
        return
    await session.execute(
        update(Satellite)
        .where(Satellite.id.in_(satellite_ids), Satellite.status == SatelliteStatus.AVAILABLE)
        .values(status=SatelliteStatus.TASKED)
    )


async def release_satellites(
    session: AsyncSession, mission_id: int, satellite_ids: set[int]
) -> None:
    """Return the tasked satellites among `satellite_ids` to available, unless another mission
    that is still executing plans to use them. Offline satellites stay offline."""
    if not satellite_ids:
        return
    others = await session.execute(
        select(Mission.plan).where(
            Mission.status == MissionStatus.EXECUTING, Mission.id != mission_id
        )
    )
    in_use: set[int] = set()
    for plan in others.scalars():
        in_use |= planned_satellite_ids(plan)
    free = satellite_ids - in_use
    if not free:
        return
    await session.execute(
        update(Satellite)
        .where(Satellite.id.in_(free), Satellite.status == SatelliteStatus.TASKED)
        .values(status=SatelliteStatus.AVAILABLE)
    )
