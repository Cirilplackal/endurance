"""Integration tests for the audit_events migration and the constraints it creates."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import Connection, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config


def _columns(connection: Connection) -> dict[str, object]:
    inspector = inspect(connection)
    if "audit_events" not in inspector.get_table_names():
        return {}
    return {c["name"]: c for c in inspector.get_columns("audit_events")}


async def _audit_columns(database_url: str) -> dict[str, object]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        columns = await connection.run_sync(_columns)
    await engine.dispose()
    return columns


def test_the_audit_events_migration_reverses_and_reapplies_cleanly(
    fresh_database_url: str,
) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    columns = asyncio.run(_audit_columns(fresh_database_url))
    assert set(columns) == {"id", "mission_id", "kind", "actor", "summary", "payload", "created_at"}

    command.downgrade(config, "0005")
    assert asyncio.run(_audit_columns(fresh_database_url)) == {}

    command.upgrade(config, "head")
    assert "payload" in asyncio.run(_audit_columns(fresh_database_url))


async def _insert(database_url: str, kind: str, mission_id: str) -> None:
    engine = create_async_engine(database_url)
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO audit_events (mission_id, kind, actor, summary) "
                f"VALUES ({mission_id}, '{kind}', 'x', 'y')"
            )
        )
    await engine.dispose()


def test_an_unknown_kind_is_refused_by_the_database(fresh_database_url: str) -> None:
    command.upgrade(alembic_config(fresh_database_url), "head")
    asyncio.run(_insert_mission(fresh_database_url))

    with pytest.raises(IntegrityError):
        asyncio.run(_insert(fresh_database_url, "gossip", "(SELECT min(id) FROM missions)"))


async def _insert_mission(database_url: str) -> None:
    engine = create_async_engine(database_url)
    async with engine.begin() as connection:
        await connection.execute(
            text("INSERT INTO missions (objective, region_bbox) VALUES ('x', '[0,0,1,1]')")
        )
    await engine.dispose()


def test_an_event_for_a_missing_mission_is_refused(fresh_database_url: str) -> None:
    command.upgrade(alembic_config(fresh_database_url), "head")

    with pytest.raises(IntegrityError):
        asyncio.run(_insert(fresh_database_url, "error", "424242"))


def test_a_known_kind_is_accepted_and_the_payload_defaults_to_an_empty_object(
    fresh_database_url: str,
) -> None:
    command.upgrade(alembic_config(fresh_database_url), "head")
    asyncio.run(_insert_mission(fresh_database_url))

    asyncio.run(_insert(fresh_database_url, "tool_call", "(SELECT min(id) FROM missions)"))

    async def payload() -> str:
        engine = create_async_engine(fresh_database_url)
        async with engine.connect() as connection:
            value = await connection.scalar(text("SELECT payload::text FROM audit_events"))
        await engine.dispose()
        return str(value)

    assert asyncio.run(payload()) == "{}"
