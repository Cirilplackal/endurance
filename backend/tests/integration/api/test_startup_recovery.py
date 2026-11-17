"""Integration tests for what the app does at startup: continue the missions a crash left behind."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.main import create_app
from app.models import Mission
from app.orchestration.graph import GraphNodes
from app.schemas.mission import MissionStatus

BBOX = [-123.5, 38.5, -120.5, 41.5]


async def test_a_mission_left_in_planning_is_picked_up_when_the_app_starts(
    database_url: str, session: AsyncSession
) -> None:
    mission = Mission(objective="Watch the fire.", region_bbox=BBOX, status=MissionStatus.PLANNING)
    session.add(mission)
    await session.commit()
    app = create_app(Settings(_env_file=None, database_url=database_url), GraphNodes())

    async with app.router.lifespan_context(app):
        await app.state.recovery_task
        await app.state.mission_runner.wait()

    await session.refresh(mission)
    assert mission.status is MissionStatus.AWAITING_APPROVAL
    assert mission.plan is not None


async def test_the_app_stops_cleanly_with_a_mission_still_running(
    database_url: str, session: AsyncSession
) -> None:
    mission = Mission(objective="Watch the fire.", region_bbox=BBOX, status=MissionStatus.PLANNING)
    session.add(mission)
    await session.commit()
    app = create_app(Settings(_env_file=None, database_url=database_url), GraphNodes())

    async with app.router.lifespan_context(app):
        pass

    # Stopping is not failing: whatever state the run reached, the row can be continued later.
    result = await session.execute(select(Mission.status).where(Mission.id == mission.id))
    assert result.scalar_one() is not MissionStatus.FAILED
