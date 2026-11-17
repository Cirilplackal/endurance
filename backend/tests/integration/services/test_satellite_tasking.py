"""Integration tests for satellite tasking on a seeded fleet in Postgres."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models import Mission, Satellite
from app.schemas.mission import MissionStatus
from app.schemas.satellite import SatelliteStatus
from app.services.satellite_tasking import (
    planned_satellite_ids,
    release_satellites,
    task_satellites,
)
from scripts.seed import load_profiles, seed_satellites

DATA_DIR: Path = Settings(_env_file=None).data_dir
AVAILABLE, TASKED, OFFLINE = (
    SatelliteStatus.AVAILABLE,
    SatelliteStatus.TASKED,
    SatelliteStatus.OFFLINE,
)


@pytest.fixture(autouse=True)
async def fleet(session: AsyncSession) -> None:
    await seed_satellites(session, load_profiles(DATA_DIR))


def plan(*satellite_ids: int) -> dict[str, Any]:
    return {
        "assignments": [
            {"satellite_id": i, "hotspot_id": 1, "start_min": 1.0, "reason": "x."}
            for i in satellite_ids
        ],
        "summary": "A plan.",
        "planner": "llm",
    }


async def statuses(session: AsyncSession) -> dict[int, SatelliteStatus]:
    rows = await session.execute(
        select(Satellite.id, Satellite.status).execution_options(populate_existing=True)
    )
    return {row.id: row.status for row in rows}


async def add_mission(session: AsyncSession, status: MissionStatus, *ids: int) -> int:
    mission = Mission(objective="x", region_bbox=[0, 0, 1, 1], status=status, plan=plan(*ids))
    session.add(mission)
    await session.commit()
    return mission.id


class TestPlannedSatelliteIds:
    def test_it_lists_each_satellite_once(self) -> None:
        assert planned_satellite_ids(plan(3, 1, 3)) == {1, 3}

    @pytest.mark.parametrize("empty", [None, {}, {"assignments": []}])
    def test_a_missing_or_empty_plan_has_none(self, empty: dict[str, Any] | None) -> None:
        assert planned_satellite_ids(empty) == set()


class TestTasking:
    async def test_it_marks_the_available_satellites_tasked(self, session: AsyncSession) -> None:
        await task_satellites(session, {1, 3})
        await session.commit()

        assert await statuses(session) == {1: TASKED, 2: AVAILABLE, 3: TASKED, 4: AVAILABLE}

    async def test_it_leaves_an_offline_satellite_offline(self, session: AsyncSession) -> None:
        await session.execute(update(Satellite).where(Satellite.id == 1).values(status=OFFLINE))
        await session.commit()

        await task_satellites(session, {1, 2})
        await session.commit()

        assert (await statuses(session))[1] is OFFLINE
        assert (await statuses(session))[2] is TASKED

    async def test_no_satellites_is_a_no_op(self, session: AsyncSession) -> None:
        await task_satellites(session, set())

        assert set((await statuses(session)).values()) == {AVAILABLE}


class TestReleasing:
    async def test_it_returns_tasked_satellites_to_available(self, session: AsyncSession) -> None:
        mission_id = await add_mission(session, MissionStatus.EXECUTING, 1, 3)
        await task_satellites(session, {1, 3})
        await session.commit()

        await release_satellites(session, mission_id, {1, 3})
        await session.commit()

        assert set((await statuses(session)).values()) == {AVAILABLE}

    async def test_it_keeps_a_satellite_another_executing_mission_still_plans_to_use(
        self, session: AsyncSession
    ) -> None:
        mine = await add_mission(session, MissionStatus.EXECUTING, 1, 3)
        await add_mission(session, MissionStatus.EXECUTING, 3)
        await task_satellites(session, {1, 3})
        await session.commit()

        await release_satellites(session, mine, {1, 3})
        await session.commit()

        assert (await statuses(session))[1] is AVAILABLE
        assert (await statuses(session))[3] is TASKED

    async def test_a_mission_that_is_not_executing_does_not_hold_a_satellite(
        self, session: AsyncSession
    ) -> None:
        mine = await add_mission(session, MissionStatus.EXECUTING, 3)
        await add_mission(session, MissionStatus.AWAITING_APPROVAL, 3)
        await add_mission(session, MissionStatus.COMPLETED, 3)
        await task_satellites(session, {3})
        await session.commit()

        await release_satellites(session, mine, {3})
        await session.commit()

        assert (await statuses(session))[3] is AVAILABLE

    async def test_it_changes_nothing_when_every_satellite_is_still_in_use(
        self, session: AsyncSession
    ) -> None:
        mine = await add_mission(session, MissionStatus.EXECUTING, 3)
        await add_mission(session, MissionStatus.EXECUTING, 3)
        await task_satellites(session, {3})
        await session.commit()

        await release_satellites(session, mine, {3})
        await session.commit()

        assert (await statuses(session))[3] is TASKED

    async def test_it_does_not_bring_an_offline_satellite_back(self, session: AsyncSession) -> None:
        mission_id = await add_mission(session, MissionStatus.EXECUTING, 1)
        await session.execute(update(Satellite).where(Satellite.id == 1).values(status=OFFLINE))
        await session.commit()

        await release_satellites(session, mission_id, {1})
        await session.commit()

        assert (await statuses(session))[1] is OFFLINE

    async def test_it_leaves_other_tasked_satellites_alone(self, session: AsyncSession) -> None:
        mission_id = await add_mission(session, MissionStatus.EXECUTING, 1)
        await task_satellites(session, {1, 2})
        await session.commit()

        await release_satellites(session, mission_id, {1})
        await session.commit()

        assert (await statuses(session))[2] is TASKED

    async def test_no_satellites_is_a_no_op(self, session: AsyncSession) -> None:
        await release_satellites(session, 1, set())
