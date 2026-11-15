"""Integration tests for the Alembic migrations against a real Postgres database."""

import asyncio

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models import Base, Satellite
from app.schemas.mission import SensorType
from tests.integration.conftest import alembic_config


def _schema_diff(connection: Connection) -> list[object]:
    return list(compare_metadata(MigrationContext.configure(connection), Base.metadata))


def _table_names(connection: Connection) -> list[str]:
    return inspect(connection).get_table_names()


def _satellite(**overrides: object) -> Satellite:
    values: dict[str, object] = {
        "id": 9,
        "name": "TEST",
        "callsign": "TST-09",
        "capability": "Thermal imaging",
        "sensor_type": SensorType.THERMAL,
        "inclination_deg": 60.0,
        "raan_deg": 90.0,
        "period_min": 92.0,
        "phase_rad": 3.1,
        "altitude_km": 380.0,
        "footprint_radius_deg": 8.0,
    }
    return Satellite(**(values | overrides))


async def test_migrated_schema_matches_models(session: AsyncSession) -> None:
    connection = await session.connection()

    assert await connection.run_sync(_schema_diff) == []


async def _list_tables(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        tables = await connection.run_sync(_table_names)
    await engine.dispose()
    return tables


# Synchronous on purpose: Alembic's env.py starts its own event loop.
def test_downgrade_to_base_drops_satellites_table(fresh_database_url: str) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "base")

    assert "satellites" not in asyncio.run(_list_tables(fresh_database_url))


async def test_battery_above_100_percent_rejected(session: AsyncSession) -> None:
    session.add(_satellite(battery_pct=101.0))

    with pytest.raises(IntegrityError):
        await session.commit()


async def test_unknown_sensor_type_rejected_by_database(session: AsyncSession) -> None:
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.exec_driver_sql(
            "INSERT INTO satellites (id, name, callsign, capability, sensor_type,"
            " inclination_deg, raan_deg, period_min, phase_rad, altitude_km,"
            " footprint_radius_deg) VALUES (9, 'TEST', 'TST-09', 'Lidar', 'lidar',"
            " 60, 90, 92, 3.1, 380, 8)"
        )
