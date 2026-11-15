"""Integration tests for the fleet seed against a freshly migrated Postgres database."""

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models import Satellite
from app.schemas.satellite import SatelliteStatus
from scripts import seed
from scripts.seed import load_profiles, seed_satellites

PROFILES = load_profiles(Settings().data_dir)


async def _count(session: AsyncSession) -> int:
    return (await session.execute(select(func.count()).select_from(Satellite))).scalar_one()


async def test_seed_on_fresh_migrated_database_gives_four_satellites(
    session: AsyncSession,
) -> None:
    await seed_satellites(session, PROFILES)

    assert await _count(session) == 4


async def test_seeding_twice_still_gives_four_satellites(session: AsyncSession) -> None:
    await seed_satellites(session, PROFILES)
    await seed_satellites(session, PROFILES)

    assert await _count(session) == 4


async def test_seeded_satellites_start_full_battery_empty_storage_and_available(
    session: AsyncSession,
) -> None:
    await seed_satellites(session, PROFILES)

    satellites = (await session.execute(select(Satellite))).scalars().all()
    assert [(s.battery_pct, s.storage_pct, s.status) for s in satellites] == [
        (100.0, 0.0, SatelliteStatus.AVAILABLE)
    ] * 4


async def test_seeded_fleet_matches_contract_identities(session: AsyncSession) -> None:
    await seed_satellites(session, PROFILES)

    rows = (
        await session.execute(
            select(Satellite.id, Satellite.name, Satellite.callsign).order_by(Satellite.id)
        )
    ).all()
    assert [tuple(row) for row in rows] == [
        (1, "ORION", "ORN-01"),
        (2, "TARS", "TRS-02"),
        (3, "PEGASUS", "PGS-03"),
        (4, "OBLIVION", "OBL-04"),
    ]


async def test_reseed_keeps_battery_storage_and_status(session: AsyncSession) -> None:
    await seed_satellites(session, PROFILES)
    await session.execute(
        update(Satellite)
        .where(Satellite.id == 1)
        .values(battery_pct=42.0, storage_pct=15.0, status=SatelliteStatus.TASKED)
    )
    await session.commit()

    await seed_satellites(session, PROFILES)

    orion = (await session.execute(select(Satellite).where(Satellite.id == 1))).scalar_one()
    await session.refresh(orion)
    assert (orion.battery_pct, orion.storage_pct, orion.status) == (
        42.0,
        15.0,
        SatelliteStatus.TASKED,
    )


async def test_reseed_refreshes_changed_profile(session: AsyncSession) -> None:
    await seed_satellites(session, PROFILES)
    changed = [PROFILES[0].model_copy(update={"period_min": 96.0}), *PROFILES[1:]]

    await seed_satellites(session, changed)

    period_min = (
        await session.execute(select(Satellite.period_min).where(Satellite.id == 1))
    ).scalar_one()
    assert period_min == 96.0


async def test_main_seeds_database_named_by_settings(
    database_url: str, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seed, "get_settings", lambda: Settings(database_url=database_url))

    await seed.main()

    assert await _count(session) == 4
