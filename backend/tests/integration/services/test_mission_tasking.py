"""Integration tests: the runner tasks the plan satellites and releases them at the end."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.models import Mission, Satellite
from app.orchestration.checkpointer import MissionCheckpointer
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import Node
from app.orchestration.state import MissionState
from app.schemas.mission import MissionStatus
from app.schemas.satellite import SatelliteStatus
from app.services.mission_runner import MissionRunner
from scripts.seed import load_profiles, seed_satellites
from tests.factories import recording_nodes

AVAILABLE, TASKED, OFFLINE = (
    SatelliteStatus.AVAILABLE,
    SatelliteStatus.TASKED,
    SatelliteStatus.OFFLINE,
)
SessionFactory = async_sessionmaker[AsyncSession]
PLAN = {
    "assignments": [
        {"satellite_id": 1, "hotspot_id": 1, "start_min": 1.0, "reason": "Optical."},
        {"satellite_id": 3, "hotspot_id": 1, "start_min": 2.0, "reason": "Thermal."},
    ],
    "summary": "Two looks.",
    "planner": "llm",
}


async def planner(state: MissionState) -> dict[str, Any]:
    """A planner that proposes a plan for satellites 1 and 3."""
    return {"plan": PLAN}


@pytest.fixture
async def session_factory(database_url: str) -> AsyncIterator[SessionFactory]:
    engine = create_async_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await seed_satellites(session, load_profiles(Settings(_env_file=None).data_dir))
    yield factory
    await engine.dispose()


def make_runner(database_url: str, factory: SessionFactory, **replacements: Node) -> MissionRunner:
    nodes = recording_nodes([], planner_allocate=planner, **replacements)
    return MissionRunner(factory, MissionCheckpointer(database_url), nodes)


async def add_mission(factory: SessionFactory) -> int:
    async with factory() as session:
        mission = Mission(objective="x", region_bbox=[0, 0, 1, 1])
        session.add(mission)
        await session.commit()
        return mission.id


async def statuses(factory: SessionFactory) -> dict[int, SatelliteStatus]:
    async with factory() as session:
        rows = await session.execute(select(Satellite.id, Satellite.status))
        return {row.id: row.status for row in rows}


def blocking(reached: asyncio.Event, release: asyncio.Event) -> Node:
    async def node(state: MissionState) -> dict[str, Any]:
        reached.set()
        await release.wait()
        return {}

    return node


async def failing(state: MissionState) -> dict[str, Any]:
    """A node that ends the mission."""
    raise MissionFailedError("No capture succeeded.")


async def test_planning_does_not_task_any_satellite(
    database_url: str, session_factory: SessionFactory
) -> None:
    runner = make_runner(database_url, session_factory)
    try:
        await runner.start(await add_mission(session_factory))
        await runner.wait()

        assert set((await statuses(session_factory)).values()) == {AVAILABLE}
    finally:
        await runner.close()


async def test_approving_tasks_the_plan_satellites_for_the_whole_execution(
    database_url: str, session_factory: SessionFactory
) -> None:
    reached, release = asyncio.Event(), asyncio.Event()
    runner = make_runner(database_url, session_factory, execute=blocking(reached, release))
    try:
        mission_id = await add_mission(session_factory)
        await runner.start(mission_id)
        await runner.wait()

        await runner.resume(mission_id, "approve", None)
        await reached.wait()

        assert await statuses(session_factory) == {1: TASKED, 2: AVAILABLE, 3: TASKED, 4: AVAILABLE}
        release.set()
        await runner.wait()
    finally:
        await runner.close()


async def test_a_completed_mission_releases_its_satellites(
    database_url: str, session_factory: SessionFactory
) -> None:
    runner = make_runner(database_url, session_factory)
    try:
        mission_id = await add_mission(session_factory)
        await runner.start(mission_id)
        await runner.wait()

        await runner.resume(mission_id, "approve", None)
        await runner.wait()

        assert set((await statuses(session_factory)).values()) == {AVAILABLE}
    finally:
        await runner.close()


async def test_a_mission_that_fails_while_executing_releases_its_satellites(
    database_url: str, session_factory: SessionFactory
) -> None:
    runner = make_runner(database_url, session_factory, execute=failing)
    try:
        mission_id = await add_mission(session_factory)
        await runner.start(mission_id)
        await runner.wait()

        await runner.resume(mission_id, "approve", None)
        await runner.wait()

        async with session_factory() as session:
            mission = (
                await session.execute(select(Mission).where(Mission.id == mission_id))
            ).scalar_one()
        assert mission.status is MissionStatus.FAILED
        assert set((await statuses(session_factory)).values()) == {AVAILABLE}
    finally:
        await runner.close()


async def test_a_rejected_mission_never_tasks_a_satellite(
    database_url: str, session_factory: SessionFactory
) -> None:
    runner = make_runner(database_url, session_factory)
    try:
        mission_id = await add_mission(session_factory)
        await runner.start(mission_id)
        await runner.wait()

        await runner.resume(mission_id, "reject", None)
        await runner.wait()

        assert set((await statuses(session_factory)).values()) == {AVAILABLE}
    finally:
        await runner.close()


async def test_a_mission_that_fails_before_executing_leaves_the_fleet_alone(
    database_url: str, session_factory: SessionFactory
) -> None:
    # Another mission's satellite must not be freed by an unrelated mission that failed in planning.
    async with session_factory() as session:
        await session.execute(update(Satellite).where(Satellite.id == 3).values(status=TASKED))
        await session.commit()
    runner = make_runner(database_url, session_factory, commander_parse=failing)
    try:
        await runner.start(await add_mission(session_factory))
        await runner.wait()

        assert (await statuses(session_factory))[3] is TASKED
    finally:
        await runner.close()


async def test_an_offline_satellite_of_the_plan_stays_offline_through_the_run(
    database_url: str, session_factory: SessionFactory
) -> None:
    async with session_factory() as session:
        await session.execute(update(Satellite).where(Satellite.id == 1).values(status=OFFLINE))
        await session.commit()
    runner = make_runner(database_url, session_factory)
    try:
        mission_id = await add_mission(session_factory)
        await runner.start(mission_id)
        await runner.wait()

        await runner.resume(mission_id, "approve", None)
        await runner.wait()

        assert (await statuses(session_factory))[1] is OFFLINE
        assert (await statuses(session_factory))[3] is AVAILABLE
    finally:
        await runner.close()
