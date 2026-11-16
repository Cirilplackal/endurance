"""Integration tests for the hotspots migration and the constraints it creates."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import Connection, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from tests.integration.conftest import alembic_config

INSERT = (
    "INSERT INTO hotspots (lat, lon, brightness_k, confidence, detected_at, source,"
    " retrieved_at, simulated) VALUES (40, -122, 350, {confidence}, '2026-11-15 10:00+00',"
    " 'firms', '2026-11-16 10:00+00', false)"
)


def _table_names(connection: Connection) -> list[str]:
    return inspect(connection).get_table_names()


async def _list_tables(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        tables = await connection.run_sync(_table_names)
    await engine.dispose()
    return tables


# Synchronous on purpose: Alembic's env.py starts its own event loop.
def test_hotspots_migration_reverses_and_reapplies_cleanly(fresh_database_url: str) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    assert "hotspots" in asyncio.run(_list_tables(fresh_database_url))

    command.downgrade(config, "0001")
    tables = asyncio.run(_list_tables(fresh_database_url))
    assert "hotspots" not in tables
    assert "satellites" in tables

    command.upgrade(config, "head")
    assert "hotspots" in asyncio.run(_list_tables(fresh_database_url))


async def test_duplicate_hotspot_detection_rejected_by_database(session: AsyncSession) -> None:
    connection = await session.connection()
    await connection.exec_driver_sql(INSERT.format(confidence=0.8))

    with pytest.raises(IntegrityError):
        await connection.exec_driver_sql(INSERT.format(confidence=0.8))


async def test_hotspot_confidence_above_one_rejected_by_database(session: AsyncSession) -> None:
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.exec_driver_sql(INSERT.format(confidence=1.5))
