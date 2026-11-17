"""Integration tests for the observations migration and the constraints it creates."""

import asyncio
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Connection, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import Settings
from scripts.seed import load_profiles, seed_satellites
from tests.integration.conftest import alembic_config

DATA_DIR: Path = Settings(_env_file=None).data_dir

INSERT = (
    "INSERT INTO observations (mission_id, satellite_id, sensor_type, hotspot_id, captured_at_min,"
    " footprint_lat, footprint_lon, reading, confidence, data_size_mb{extra_columns}) "
    "VALUES ({mission_id}, 3, 'thermal', {hotspot_id}, {at_min}, 1.0, 2.0,"
    " '{{\"brightness_k\": 350}}', {confidence}, 40{extra_values})"
)


def _tables(connection: Connection) -> list[str]:
    return inspect(connection).get_table_names()


async def _list_tables(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        tables = await connection.run_sync(_tables)
    await engine.dispose()
    return tables


def test_the_observations_migration_reverses_and_reapplies_cleanly(
    fresh_database_url: str,
) -> None:
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    assert "observations" in asyncio.run(_list_tables(fresh_database_url))

    command.downgrade(config, "0004")
    tables = asyncio.run(_list_tables(fresh_database_url))
    assert "observations" not in tables
    assert {"missions", "hotspots", "satellites"} <= set(tables)

    command.upgrade(config, "head")
    assert "observations" in asyncio.run(_list_tables(fresh_database_url))


async def _prepare(session: AsyncSession) -> tuple[int, int]:
    """A seeded fleet, one hotspot and one mission; returns the mission and hotspot IDs."""
    await seed_satellites(session, load_profiles(DATA_DIR))
    connection = await session.connection()
    hotspot = await connection.execute(
        text(
            "INSERT INTO hotspots (lat, lon, brightness_k, confidence, detected_at, source,"
            " retrieved_at, simulated) VALUES (1, 2, 350, 0.8, now(), 'synthetic', now(), true)"
            " RETURNING id"
        )
    )
    mission = await connection.execute(
        text(
            "INSERT INTO missions (objective, region_bbox)"
            " VALUES ('x', '[0, 0, 1, 1]') RETURNING id"
        )
    )
    await session.commit()
    return mission.scalar_one(), hotspot.scalar_one()


def _insert(
    mission_id: int, hotspot_id: int, at_min: float = 5.0, confidence: float = 0.5, **extra: str
) -> str:
    return INSERT.format(
        mission_id=mission_id,
        hotspot_id=hotspot_id,
        at_min=at_min,
        confidence=confidence,
        extra_columns="".join(f", {name}" for name in extra),
        extra_values="".join(f", {value}" for value in extra.values()),
    )


async def test_the_same_mission_satellite_hotspot_and_time_cannot_be_stored_twice(
    session: AsyncSession,
) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()
    await connection.execute(text(_insert(mission_id, hotspot_id)))

    with pytest.raises(IntegrityError):
        await connection.execute(text(_insert(mission_id, hotspot_id)))


async def test_another_time_for_the_same_pair_is_a_new_row(session: AsyncSession) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()
    await connection.execute(text(_insert(mission_id, hotspot_id, at_min=5.0)))

    await connection.execute(text(_insert(mission_id, hotspot_id, at_min=35.0)))

    count = (await connection.execute(text("SELECT count(*) FROM observations"))).scalar_one()
    assert count == 2


@pytest.mark.parametrize("confidence", [-0.1, 1.1])
async def test_a_confidence_outside_zero_to_one_is_refused(
    session: AsyncSession, confidence: float
) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.execute(text(_insert(mission_id, hotspot_id, confidence=confidence)))


async def test_an_observation_cannot_claim_to_be_real(session: AsyncSession) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.execute(text(_insert(mission_id, hotspot_id, simulated="false")))


async def test_an_unknown_sensor_is_refused(session: AsyncSession) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.execute(
            text(_insert(mission_id, hotspot_id).replace("'thermal'", "'sonar'"))
        )


async def test_an_observation_needs_a_mission_a_satellite_and_a_hotspot(
    session: AsyncSession,
) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()

    with pytest.raises(IntegrityError):
        await connection.execute(text(_insert(9999, hotspot_id)))


async def test_deleting_a_mission_deletes_its_observations(session: AsyncSession) -> None:
    mission_id, hotspot_id = await _prepare(session)
    connection = await session.connection()
    await connection.execute(text(_insert(mission_id, hotspot_id)))

    await connection.execute(text(f"DELETE FROM missions WHERE id = {mission_id}"))

    count = (await connection.execute(text("SELECT count(*) FROM observations"))).scalar_one()
    assert count == 0
