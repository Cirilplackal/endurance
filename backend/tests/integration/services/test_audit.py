"""Integration tests for the audit log and its table on a migrated Postgres."""

import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import AuditEvent, Mission
from app.schemas.audit import AuditKind
from app.services.audit import AuditLog, list_audit_events

NOW = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)


@pytest.fixture
async def sessions(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def log(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[AuditLog]:
    audit = AuditLog(sessions)
    yield audit
    await audit.close()


async def add_mission(sessions: async_sessionmaker[AsyncSession]) -> int:
    async with sessions() as session:
        mission = Mission(objective="Watch.", region_bbox=[0, 0, 1, 1])
        session.add(mission)
        await session.commit()
        return mission.id


async def test_events_are_stored_and_listed_in_the_order_they_were_recorded(
    log: AuditLog, sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    mission_id = await add_mission(sessions)

    for i in range(10):
        log.record(mission_id, AuditKind.TOOL_CALL, "find_passes", f"call {i}", {"i": i})
    await log.flush()

    listed = await list_audit_events(session, mission_id)
    assert [e.summary for e in listed] == [f"call {i}" for i in range(10)]
    assert [e.payload["i"] for e in listed] == list(range(10))
    assert [e.id for e in listed] == sorted(e.id for e in listed)


async def test_a_row_keeps_the_time_it_was_recorded_with_not_the_time_it_was_written(
    log: AuditLog, sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    mission_id = await add_mission(sessions)
    earlier = NOW - timedelta(days=1)

    log.record(mission_id, AuditKind.STATE_CHANGE, "system", "moved", {}, earlier)
    await log.flush()

    assert (await list_audit_events(session, mission_id))[0].created_at == earlier


async def test_each_kind_can_be_stored(
    log: AuditLog, sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    mission_id = await add_mission(sessions)

    for kind in AuditKind:
        log.record(mission_id, kind, "x", kind.value)
    await log.flush()

    assert [e.kind for e in await list_audit_events(session, mission_id)] == list(AuditKind)


async def test_an_event_for_a_mission_that_does_not_exist_is_logged_and_later_events_still_land(
    log: AuditLog,
    sessions: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    mission_id = await add_mission(sessions)

    with caplog.at_level(logging.ERROR):
        log.record(999_999, AuditKind.ERROR, "system", "orphan")
        log.record(mission_id, AuditKind.ERROR, "system", "kept")
        await log.flush()

    assert "could not write an audit event" in caplog.text
    assert [e.summary for e in await list_audit_events(session, mission_id)] == ["kept"]


async def test_a_mission_with_no_events_has_an_empty_list(session: AsyncSession) -> None:
    assert await list_audit_events(session, 123_456) == []


async def test_events_are_deleted_with_their_mission(
    log: AuditLog, sessions: async_sessionmaker[AsyncSession]
) -> None:
    mission_id = await add_mission(sessions)
    log.record(mission_id, AuditKind.ERROR, "system", "gone soon")
    await log.flush()

    async with sessions() as session:
        await session.execute(delete(Mission).where(Mission.id == mission_id))
        await session.commit()
        count = await session.scalar(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.mission_id == mission_id)
        )

    assert count == 0
