"""Integration tests for stored captures: real Postgres, with hotspots placed under a satellite.

A hotspot "under" a satellite at a sim time is at the point the engine says the satellite is
over then, so the capture is in its footprint and every resource figure can be worked out by hand.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.models import Hotspot, Mission, Observation, Satellite
from app.schemas.hotspot import HotspotSource
from app.schemas.mission import MissionStatus
from app.schemas.observation import ObservationRequest
from app.schemas.satellite import SatelliteStatus
from app.services.fleet import to_state
from app.services.observations import preview_observation, record_observation
from app.simulation.engine import position
from scripts.seed import load_profiles, seed_satellites

DATA_DIR: Path = Settings(_env_file=None).data_dir
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
# Sim time of the first capture, in minutes; any instant would do.
T0 = 27_000_000.0
# Satellite 3 carries the thermal sensor.
THERMAL = 3


@pytest.fixture
async def mission(session: AsyncSession) -> Mission:
    """An executing mission on a seeded fleet."""
    await seed_satellites(session, load_profiles(DATA_DIR))
    row = Mission(
        objective="Watch the fire.",
        region_bbox=[-180.0, -60.0, 180.0, 75.0],
        status=MissionStatus.EXECUTING,
    )
    session.add(row)
    await session.commit()
    return row


async def hotspot_under(session: AsyncSession, satellite_id: int, t_min: float) -> Hotspot:
    """A hotspot at the point satellite `satellite_id` is over at sim time `t_min`."""
    satellite = await session.get(Satellite, satellite_id)
    assert satellite is not None
    here = position(to_state(satellite), t_min)
    hotspot = Hotspot(
        lat=here.lat_deg,
        lon=here.lon_deg,
        brightness_k=350.0,
        confidence=0.8,
        # Distinct per hotspot: the table is unique on source, position and detection time.
        detected_at=NOW + timedelta(minutes=t_min % 1000),
        source=HotspotSource.SYNTHETIC,
        retrieved_at=NOW,
        simulated=True,
    )
    session.add(hotspot)
    await session.commit()
    return hotspot


def request(
    mission: Mission, hotspot: Hotspot, at_min: float, satellite_id: int = THERMAL
) -> ObservationRequest:
    return ObservationRequest(
        mission_id=mission.id, satellite_id=satellite_id, hotspot_id=hotspot.id, at_min=at_min
    )


async def levels(session: AsyncSession, satellite_id: int = THERMAL) -> tuple[float, float]:
    """The stored battery and storage of a satellite, read fresh."""
    row = (
        await session.execute(
            select(Satellite.battery_pct, Satellite.storage_pct)
            .where(Satellite.id == satellite_id)
            .execution_options(populate_existing=True)
        )
    ).one()
    return row.battery_pct, row.storage_pct


async def stored_count(session: AsyncSession) -> int:
    return (await session.execute(select(func.count()).select_from(Observation))).scalar_one()


class TestStoring:
    async def test_a_capture_with_a_mission_is_stored_and_returned_as_persisted(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)

        result = await record_observation(session, request(mission, hotspot, T0))

        assert result.persisted is True
        assert result.simulated is True
        assert result.observation_id is not None
        row = await session.get(Observation, result.observation_id)
        assert row is not None
        assert (row.mission_id, row.satellite_id, row.hotspot_id) == (mission.id, 3, hotspot.id)
        assert row.captured_at_min == T0
        assert row.simulated is True
        assert set(row.reading) == {"brightness_k"}
        assert 0 <= row.confidence <= 1
        assert row.data_size_mb == 40.0

    @pytest.mark.parametrize(
        ("satellite_id", "keys"),
        [
            (1, {"smoke_visible", "resolution_m"}),
            (2, {"burn_area_km2"}),
            (3, {"brightness_k"}),
            (4, {"cloud_cover_pct", "wind_kph", "wind_dir_deg"}),
        ],
    )
    async def test_the_stored_reading_has_the_shape_of_the_sensor(
        self, session: AsyncSession, mission: Mission, satellite_id: int, keys: set[str]
    ) -> None:
        hotspot = await hotspot_under(session, satellite_id, T0)

        result = await record_observation(session, request(mission, hotspot, T0, satellite_id))

        row = await session.get(Observation, result.observation_id)
        assert row is not None
        assert set(row.reading) == keys

    async def test_without_a_mission_a_capture_is_only_a_preview(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)

        result = await preview_observation(
            session, ObservationRequest(satellite_id=THERMAL, hotspot_id=hotspot.id, at_min=T0)
        )

        assert result.persisted is False
        assert result.observation_id is None
        assert await stored_count(session) == 0
        assert await levels(session) == (100.0, 0.0)


class TestResources:
    async def test_the_first_capture_costs_three_percent_battery_and_five_storage(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)

        await record_observation(session, request(mission, hotspot, T0))

        assert await levels(session) == (97.0, 5.0)

    async def test_the_first_capture_has_no_recharge_before_it(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(battery_pct=50.0)
        )
        await session.commit()
        hotspot = await hotspot_under(session, THERMAL, T0)

        await record_observation(session, request(mission, hotspot, T0))

        assert (await levels(session))[0] == 47.0

    async def test_the_next_capture_recharges_for_the_time_since_the_previous_one(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        # By hand: 100 - 3 = 97 after the first. Ten minutes later: 97 + 0.04 * 10 = 97.4,
        # then 97.4 - 3 = 94.4. Storage: 5, then 10.
        first = await hotspot_under(session, THERMAL, T0)
        second = await hotspot_under(session, THERMAL, T0 + 10)

        await record_observation(session, request(mission, first, T0))
        await record_observation(session, request(mission, second, T0 + 10))

        battery, storage = await levels(session)
        assert battery == pytest.approx(94.4)
        assert storage == pytest.approx(10.0)

    async def test_recharge_stops_at_one_hundred_percent(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        # 97 after the first; two thousand minutes of charging would give 177, kept at 100;
        # then 100 - 3 = 97.
        first = await hotspot_under(session, THERMAL, T0)
        later = await hotspot_under(session, THERMAL, T0 + 2000)

        await record_observation(session, request(mission, first, T0))
        await record_observation(session, request(mission, later, T0 + 2000))

        assert (await levels(session))[0] == pytest.approx(97.0)

    async def test_recharge_can_bring_a_low_battery_back_over_the_limit(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        # 100 minutes of charging adds 4 percent: 9.9 would be refused alone, 13.9 is allowed.
        first = await hotspot_under(session, THERMAL, T0)
        later = await hotspot_under(session, THERMAL, T0 + 100)
        await record_observation(session, request(mission, first, T0))
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(battery_pct=9.9)
        )
        await session.commit()

        await record_observation(session, request(mission, later, T0 + 100))

        assert (await levels(session))[0] == pytest.approx(9.9 + 4.0 - 3.0)

    async def test_resources_follow_the_sensor_data_not_the_sensor_type(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, 2, T0)

        await record_observation(session, request(mission, hotspot, T0, 2))

        # Every sensor costs the same battery and storage percent; only the data size differs.
        assert await levels(session, 2) == (97.0, 5.0)


class TestRunningTwice:
    async def test_the_same_capture_again_creates_no_second_row_and_no_second_charge(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)

        first = await record_observation(session, request(mission, hotspot, T0))
        second = await record_observation(session, request(mission, hotspot, T0))

        assert second.observation_id == first.observation_id
        assert second.persisted is True
        assert second.reading == first.reading
        assert await stored_count(session) == 1
        assert await levels(session) == (97.0, 5.0)

    async def test_a_repeat_is_answered_even_after_the_satellite_ran_out_of_battery(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)
        first = await record_observation(session, request(mission, hotspot, T0))
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(battery_pct=1.0)
        )
        await session.commit()

        again = await record_observation(session, request(mission, hotspot, T0))

        assert again.observation_id == first.observation_id
        assert (await levels(session))[0] == 1.0


class TestTwoRequestsAtOnce:
    async def test_the_same_capture_sent_twice_at_once_is_stored_and_charged_once(
        self, session: AsyncSession, mission: Mission, database_url: str
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)
        capture = request(mission, hotspot, T0)
        engine = create_async_engine(database_url)
        try:
            async with (
                async_sessionmaker(engine, expire_on_commit=False)() as first,
                async_sessionmaker(engine, expire_on_commit=False)() as second,
            ):
                # Both find nothing stored; one waits for the satellite lock, then finds the row.
                results = await asyncio.gather(
                    record_observation(first, capture), record_observation(second, capture)
                )
        finally:
            await engine.dispose()

        assert results[0].observation_id == results[1].observation_id
        assert await stored_count(session) == 1
        assert await levels(session) == (97.0, 5.0)


class TestARepeatAfterTheMissionEnded:
    async def test_a_stored_capture_is_still_returned_when_the_mission_has_completed(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)
        first = await record_observation(session, request(mission, hotspot, T0))
        await session.execute(
            update(Mission).where(Mission.id == mission.id).values(status=MissionStatus.COMPLETED)
        )
        await session.commit()

        again = await record_observation(session, request(mission, hotspot, T0))

        assert again.observation_id == first.observation_id
        assert await stored_count(session) == 1


class TestRefusals:
    async def test_a_satellite_below_the_battery_limit_is_refused_and_nothing_changes(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(battery_pct=10.0)
        )
        await session.commit()
        hotspot = await hotspot_under(session, THERMAL, T0)

        with pytest.raises(AppError) as refused:
            await record_observation(session, request(mission, hotspot, T0))

        assert refused.value.code == "satellite_cannot_capture"
        assert "battery" in refused.value.message
        assert await stored_count(session) == 0
        assert await levels(session) == (10.0, 0.0)

    async def test_a_satellite_with_full_storage_is_refused(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(storage_pct=100.0)
        )
        await session.commit()
        hotspot = await hotspot_under(session, THERMAL, T0)

        with pytest.raises(AppError, match="storage is full"):
            await record_observation(session, request(mission, hotspot, T0))

    async def test_an_offline_satellite_is_refused(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(status=SatelliteStatus.OFFLINE)
        )
        await session.commit()
        hotspot = await hotspot_under(session, THERMAL, T0)

        with pytest.raises(AppError, match="offline"):
            await record_observation(session, request(mission, hotspot, T0))

    async def test_a_hotspot_out_of_the_footprint_is_refused_and_not_charged(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)

        # Twenty minutes on, the satellite is far from where it was.
        with pytest.raises(AppError) as refused:
            await record_observation(session, request(mission, hotspot, T0 + 20))

        assert refused.value.code == "hotspot_not_in_footprint"
        assert await stored_count(session) == 0
        assert await levels(session) == (100.0, 0.0)

    async def test_the_same_satellite_cannot_capture_the_same_hotspot_within_the_cooldown(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0 + 10)
        # An earlier capture of this hotspot by this satellite, ten minutes before.
        session.add(
            Observation(
                mission_id=mission.id,
                satellite_id=THERMAL,
                sensor_type="thermal",
                hotspot_id=hotspot.id,
                captured_at_min=T0,
                footprint_lat=0.0,
                footprint_lon=0.0,
                reading={"brightness_k": 350.0},
                confidence=0.5,
                data_size_mb=40.0,
            )
        )
        await session.commit()

        with pytest.raises(AppError) as refused:
            await record_observation(session, request(mission, hotspot, T0 + 10))

        assert refused.value.code == "capture_cooldown"
        assert await stored_count(session) == 1

    async def test_a_capture_exactly_one_cooldown_later_is_allowed(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0 + 30)
        session.add(
            Observation(
                mission_id=mission.id,
                satellite_id=THERMAL,
                sensor_type="thermal",
                hotspot_id=hotspot.id,
                captured_at_min=T0,
                footprint_lat=0.0,
                footprint_lon=0.0,
                reading={"brightness_k": 350.0},
                confidence=0.5,
                data_size_mb=40.0,
            )
        )
        await session.commit()

        result = await record_observation(session, request(mission, hotspot, T0 + 30))

        assert result.persisted is True

    async def test_another_satellite_may_capture_a_hotspot_inside_the_cooldown(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        # The cooldown is per satellite and hotspot (docs/contracts.md, section 1).
        hotspot = await hotspot_under(session, THERMAL, T0)
        optical = await hotspot_under(session, 1, T0)
        await record_observation(session, request(mission, hotspot, T0))

        result = await record_observation(session, request(mission, optical, T0, 1))

        assert result.persisted is True

    @pytest.mark.parametrize(
        "status",
        [
            MissionStatus.DRAFT,
            MissionStatus.PLANNING,
            MissionStatus.AWAITING_APPROVAL,
            MissionStatus.COMPLETED,
        ],
    )
    async def test_only_an_executing_mission_may_store_a_capture(
        self, session: AsyncSession, mission: Mission, status: MissionStatus
    ) -> None:
        await session.execute(update(Mission).where(Mission.id == mission.id).values(status=status))
        await session.commit()
        hotspot = await hotspot_under(session, THERMAL, T0)

        with pytest.raises(AppError) as refused:
            await record_observation(session, request(mission, hotspot, T0))

        assert refused.value.code == "mission_not_executing"
        assert status.value in refused.value.message
        assert await stored_count(session) == 0

    async def test_an_unknown_mission_is_not_found(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)

        with pytest.raises(NotFoundError, match="Mission 999"):
            await record_observation(
                session,
                ObservationRequest(
                    mission_id=999, satellite_id=THERMAL, hotspot_id=hotspot.id, at_min=T0
                ),
            )

    async def test_an_unknown_satellite_or_hotspot_is_not_found(
        self, session: AsyncSession, mission: Mission
    ) -> None:
        hotspot = await hotspot_under(session, THERMAL, T0)
        # A refusal rolls the session back, which expires the loaded rows: read the IDs first.
        mission_id, hotspot_id = mission.id, hotspot.id

        with pytest.raises(NotFoundError, match="Satellite 99"):
            await record_observation(
                session,
                ObservationRequest(
                    mission_id=mission_id, satellite_id=99, hotspot_id=hotspot_id, at_min=T0
                ),
            )
        with pytest.raises(NotFoundError, match="Hotspot 99999"):
            await record_observation(
                session,
                ObservationRequest(
                    mission_id=mission_id, satellite_id=THERMAL, hotspot_id=99999, at_min=T0
                ),
            )

    async def test_a_refused_capture_does_not_leave_the_satellite_locked(
        self, session: AsyncSession, mission: Mission, database_url: str
    ) -> None:
        await session.execute(
            update(Satellite).where(Satellite.id == THERMAL).values(battery_pct=10.0)
        )
        await session.commit()
        hotspot = await hotspot_under(session, THERMAL, T0)
        with pytest.raises(AppError):
            await record_observation(session, request(mission, hotspot, T0))

        # Another connection must be able to take the row at once; a lock left behind would fail.
        engine = create_async_engine(database_url)
        try:
            async with engine.connect() as other:
                await other.execute(
                    select(Satellite.id).where(Satellite.id == THERMAL).with_for_update(nowait=True)
                )
        finally:
            await engine.dispose()
