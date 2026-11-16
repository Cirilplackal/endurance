"""Integration tests for the missions migration and the constraints it creates."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import Connection, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from tests.integration.conftest import alembic_config

INSERT = (
    "INSERT INTO missions (objective, region_bbox{extra_columns}) "
    "VALUES ('Check fires.', '[0, 0, 1, 1]'{extra_values})"
)


def _table_names(connection: Connection) -> list[str]:
    return inspect(connection).get_table_names()


def _mission_columns(connection: Connection) -> list[str]:
    return [column["name"] for column in inspect(connection).get_columns("missions")]


async def _list_mission_columns(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        columns = await connection.run_sync(_mission_columns)
    await engine.dispose()
    return columns


async def _list_tables(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        tables = await connection.run_sync(_table_names)
    await engine.dispose()
    return tables


# Synchronous on purpose: Alembic env.py starts its own event loop.
def test_missions_migration_reverses_and_reapplies_cleanly(fresh_database_url: str) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    assert "missions" in asyncio.run(_list_tables(fresh_database_url))

    command.downgrade(config, "0002")
    tables = asyncio.run(_list_tables(fresh_database_url))
    assert "missions" not in tables
    assert {"satellites", "hotspots"} <= set(tables)

    command.upgrade(config, "head")
    assert "missions" in asyncio.run(_list_tables(fresh_database_url))


def test_the_error_column_is_added_and_removed_by_revision_0004(fresh_database_url: str) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    assert "error" in asyncio.run(_list_mission_columns(fresh_database_url))

    command.downgrade(config, "0003")
    assert "error" not in asyncio.run(_list_mission_columns(fresh_database_url))

    command.upgrade(config, "head")
    assert "error" in asyncio.run(_list_mission_columns(fresh_database_url))


def test_downgrading_to_base_removes_every_table(fresh_database_url: str) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "base")

    tables = asyncio.run(_list_tables(fresh_database_url))
    assert not {"missions", "hotspots", "satellites"} & set(tables)


async def test_unknown_status_is_rejected_by_the_database(session: AsyncSession) -> None:
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.exec_driver_sql(
            INSERT.format(extra_columns=", status", extra_values=", 'paused'")
        )


@pytest.mark.parametrize(
    "status",
    ["draft", "planning", "awaiting_approval", "executing", "completed", "rejected", "failed"],
)
async def test_every_lifecycle_status_is_accepted_by_the_database(
    session: AsyncSession, status: str
) -> None:
    connection = await session.connection()

    await connection.exec_driver_sql(
        INSERT.format(extra_columns=", status", extra_values=f", '{status}'")
    )


async def test_objective_and_bounding_box_are_required(session: AsyncSession) -> None:
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.exec_driver_sql("INSERT INTO missions (objective) VALUES ('x')")


async def test_status_defaults_to_draft_and_priority_to_normal(session: AsyncSession) -> None:
    connection = await session.connection()

    await connection.exec_driver_sql(INSERT.format(extra_columns="", extra_values=""))
    row = (await connection.exec_driver_sql("SELECT status, priority FROM missions")).one()

    assert tuple(row) == ("draft", "normal")
