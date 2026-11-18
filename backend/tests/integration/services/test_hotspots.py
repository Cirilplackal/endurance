"""Integration tests for the hotspot service on a migrated Postgres, with a fake FIRMS."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import Settings
from app.main import create_app
from app.models import Hotspot, Mission, Observation
from app.schemas.hotspot import HotspotSource
from app.schemas.mission import SensorType
from app.services.hotspots import HotspotService
from tests.factories import orion

DATA_DIR = Settings(_env_file=None).data_dir
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
# Around northern California: holds five synthetic incidents.
CALIFORNIA = (-123.5, 38.5, -120.5, 41.5)
HEADER = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,"
    "confidence,version,bright_ti5,frp,daynight"
)
FIRMS_CSV = (
    HEADER
    + "\n40.1,-122.1,345.6,0.39,0.36,2026-11-16,0942,N,VIIRS,n,2.0NRT,290.1,4.2,N"
    + "\n40.5,-121.7,367.2,0.40,0.37,2026-11-16,1318,N,VIIRS,h,2.0NRT,301.4,12.8,D\n"
)

Handler = Callable[[httpx.Request], httpx.Response]


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


class FakeFirms:
    """A stand-in for the FIRMS server that counts requests; `handler` decides each answer."""

    def __init__(self, handler: Handler | None = None) -> None:
        self.requests = 0
        self._handler = handler

    def transport(self) -> httpx.MockTransport:
        """Return a transport that never touches the network."""

        def handle(request: httpx.Request) -> httpx.Response:
            self.requests += 1
            if self._handler is not None:
                return self._handler(request)
            return httpx.Response(200, text=FIRMS_CSV)

        return httpx.MockTransport(handle)


class Clock:
    """A settable clock for the service."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _service(firms: FakeFirms, key: str = "KEY", clock: Clock | None = None) -> HotspotService:
    client = httpx.AsyncClient(transport=firms.transport())
    return HotspotService(client, key, DATA_DIR, clock or Clock(NOW))


async def _count(session: AsyncSession) -> int:
    return (await session.execute(select(func.count()).select_from(Hotspot))).scalar_one()


async def test_refresh_without_key_stores_synthetic_hotspots(session: AsyncSession) -> None:
    firms = FakeFirms()
    service = _service(firms, key="")

    outcome = await service.refresh(session, CALIFORNIA)

    rows = await service.list_hotspots(session)
    assert outcome.source == HotspotSource.SYNTHETIC
    assert len(rows) == 5
    assert all(r.source == "synthetic" and r.simulated for r in rows)
    assert firms.requests == 0


async def test_refresh_with_key_stores_firms_hotspots(session: AsyncSession) -> None:
    service = _service(FakeFirms())

    outcome = await service.refresh(session, CALIFORNIA)

    rows = await service.list_hotspots(session)
    assert outcome.source == HotspotSource.FIRMS
    assert outcome.stored == 2
    assert [r.brightness_k for r in rows] == [367.2, 345.6]
    assert all(r.source == "firms" and not r.simulated for r in rows)
    assert all(r.retrieved_at == NOW for r in rows)


@pytest.mark.parametrize(
    "answer",
    [
        _timeout,
        lambda _request: httpx.Response(500, text="boom"),
        lambda _request: httpx.Response(200, text=FIRMS_CSV.replace("345.6", "hot")),
        lambda _request: httpx.Response(200, text="Invalid MAP_KEY."),
    ],
    ids=["timeout", "error status", "malformed row", "plain text body"],
)
async def test_firms_failure_falls_back_to_synthetic(
    session: AsyncSession, answer: Handler
) -> None:
    firms = FakeFirms(answer)

    outcome = await _service(firms).refresh(session, CALIFORNIA)

    assert outcome.source == HotspotSource.SYNTHETIC
    assert "FIRMS unavailable" in outcome.reason
    assert await _count(session) == 5
    assert firms.requests == 1


async def test_refreshing_twice_inside_fifteen_minutes_makes_one_firms_request(
    session: AsyncSession,
) -> None:
    firms = FakeFirms()
    clock = Clock(NOW)
    service = _service(firms, clock=clock)

    await service.refresh(session, CALIFORNIA)
    clock.now = NOW + timedelta(minutes=14)
    second = await service.refresh(session, CALIFORNIA)

    assert firms.requests == 1
    assert second.stored == 0
    assert await _count(session) == 2


async def test_refreshing_after_fifteen_minutes_fetches_again_without_duplicates(
    session: AsyncSession,
) -> None:
    firms = FakeFirms()
    clock = Clock(NOW)
    service = _service(firms, clock=clock)

    await service.refresh(session, CALIFORNIA)
    clock.now = NOW + timedelta(minutes=16)
    await service.refresh(session, CALIFORNIA)

    assert firms.requests == 2
    assert await _count(session) == 2
    rows = await service.list_hotspots(session)
    assert all(r.retrieved_at == clock.now for r in rows)


async def test_refreshing_synthetic_twice_does_not_duplicate_rows(session: AsyncSession) -> None:
    service = _service(FakeFirms(), key="")

    await service.refresh(session, CALIFORNIA)
    await service.refresh(session, CALIFORNIA)

    assert await _count(session) == 5


async def test_synthetic_rows_are_not_duplicated_across_hours_of_one_day(
    session: AsyncSession,
) -> None:
    clock = Clock(NOW)
    service = _service(FakeFirms(), key="", clock=clock)

    await service.refresh(session, CALIFORNIA)
    clock.now = NOW + timedelta(hours=8)
    await service.refresh(session, CALIFORNIA)

    assert await _count(session) == 5


async def test_seed_if_empty_stores_all_forty_incidents(session: AsyncSession) -> None:
    stored = await _service(FakeFirms()).seed_if_empty(session)

    assert stored == 40
    assert await _count(session) == 40


async def test_seed_if_empty_leaves_existing_hotspots_alone(session: AsyncSession) -> None:
    service = _service(FakeFirms())
    await service.refresh(session, CALIFORNIA)
    before = await _count(session)

    stored = await service.seed_if_empty(session)

    assert stored == 0
    assert await _count(session) == before


async def test_list_orders_strongest_first_and_honours_limit(session: AsyncSession) -> None:
    service = _service(FakeFirms())
    await service.seed_if_empty(session)

    top = await service.list_hotspots(session, limit=5)

    assert len(top) == 5
    brightness = [h.brightness_k for h in top]
    assert brightness == sorted(brightness, reverse=True)


async def test_list_filters_by_bbox(session: AsyncSession) -> None:
    service = _service(FakeFirms())
    await service.seed_if_empty(session)

    inside = await service.list_hotspots(session, CALIFORNIA)

    assert len(inside) == 5
    assert all(-123.5 <= h.lon <= -120.5 and 38.5 <= h.lat <= 41.5 for h in inside)


async def test_list_supports_a_bbox_across_the_antimeridian(session: AsyncSession) -> None:
    service = _service(FakeFirms())
    await service.seed_if_empty(session)

    # Around Fiji and the date line: no synthetic fires there.
    assert await service.list_hotspots(session, (170.0, -25.0, -170.0, -10.0)) == []


def test_fresh_database_has_the_synthetic_incidents_after_startup(database_url: str) -> None:
    settings = Settings(_env_file=None, database_url=database_url)

    with TestClient(create_app(settings)):
        pass

    async def count() -> int:
        engine = create_async_engine(database_url)
        try:
            async with engine.connect() as connection:
                result = await connection.execute(select(func.count()).select_from(Hotspot))
                return result.scalar_one()
        finally:
            await engine.dispose()

    assert asyncio.run(count()) == 40


def test_app_starts_when_the_database_is_unreachable() -> None:
    settings = Settings(
        _env_file=None, database_url="postgresql+asyncpg://nobody:x@127.0.0.1:1/none"
    )

    with TestClient(create_app(settings)) as client:
        assert client.get("/sim/clock").status_code == 200


async def test_list_can_be_limited_to_one_source(session: AsyncSession) -> None:
    service = _service(FakeFirms())
    await service.seed_if_empty(session)
    await service.refresh(session, CALIFORNIA)

    synthetic = await service.list_hotspots(session, CALIFORNIA, source=HotspotSource.SYNTHETIC)
    firms = await service.list_hotspots(session, CALIFORNIA, source=HotspotSource.FIRMS)
    both = await service.list_hotspots(session, CALIFORNIA)

    assert len(synthetic) == 5
    assert len(firms) == 2
    assert len(both) == 7


async def _capture(
    session: AsyncSession, mission_id: int, satellite_id: int, hotspot_id: int, at_min: float
) -> None:
    session.add(
        Observation(
            mission_id=mission_id,
            satellite_id=satellite_id,
            sensor_type=SensorType.THERMAL,
            hotspot_id=hotspot_id,
            captured_at_min=at_min,
            footprint_lat=0.0,
            footprint_lon=0.0,
            reading={"brightness_k": 340.0},
            confidence=0.6,
            data_size_mb=40.0,
        )
    )
    await session.commit()


class TestObservedAtMin:
    async def _setup(self, session: AsyncSession) -> tuple[list[int], int, int]:
        """Seed the incidents, a satellite and two missions; return hotspot IDs and mission IDs."""
        service = _service(FakeFirms())
        await service.seed_if_empty(session)
        session.add(orion())
        first = Mission(objective="x", region_bbox=[0, 0, 1, 1])
        second = Mission(objective="y", region_bbox=[0, 0, 1, 1])
        session.add_all([first, second])
        await session.commit()
        ids = [h.id for h in await service.list_hotspots(session, limit=3)]
        return ids, first.id, second.id

    async def test_a_hotspot_nobody_captured_has_none(self, session: AsyncSession) -> None:
        await self._setup(session)

        listed = await _service(FakeFirms()).list_hotspots(session)

        assert {h.observed_at_min for h in listed} == {None}

    async def test_a_captured_hotspot_reports_its_capture_time(self, session: AsyncSession) -> None:
        ids, first, _ = await self._setup(session)
        await _capture(session, first, 1, ids[0], 500.0)

        listed = {h.id: h for h in await _service(FakeFirms()).list_hotspots(session)}

        assert listed[ids[0]].observed_at_min == 500.0
        assert listed[ids[1]].observed_at_min is None

    async def test_it_is_the_earliest_capture_across_missions(self, session: AsyncSession) -> None:
        ids, first, second = await self._setup(session)
        await _capture(session, second, 1, ids[0], 900.0)
        await _capture(session, first, 1, ids[0], 700.0)

        listed = {h.id: h for h in await _service(FakeFirms()).list_hotspots(session)}

        assert listed[ids[0]].observed_at_min == 700.0

    async def test_the_limit_and_the_order_do_not_change(self, session: AsyncSession) -> None:
        ids, first, _ = await self._setup(session)
        await _capture(session, first, 1, ids[2], 500.0)

        listed = await _service(FakeFirms()).list_hotspots(session, limit=3)

        assert [h.id for h in listed] == ids
