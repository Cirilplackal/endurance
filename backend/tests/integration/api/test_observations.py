"""Integration tests for POST /internal/observations: real fleet and hotspots in Postgres."""

from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Mission, Observation, Satellite
from app.schemas.mission import MissionStatus
from app.schemas.satellite import SatelliteStatus

WORLD_LAND = [-180.0, -60.0, 180.0, 75.0]


async def _a_pass(client: httpx.AsyncClient, satellite_id: int | None = None) -> dict[str, Any]:
    """Return a real pass (optionally for one satellite) to aim an observation at."""
    response = await client.post("/internal/passes", json={"region_bbox": WORLD_LAND})
    passes: list[dict[str, Any]] = response.json()["passes"]
    return next(p for p in passes if satellite_id in (None, p["satellite_id"]))


def _body(found: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    return {
        "satellite_id": found["satellite_id"],
        "hotspot_id": found["hotspot_id"],
        "at_min": found["start_min"],
    } | overrides


async def test_capture_inside_the_footprint_returns_a_preview(client: httpx.AsyncClient) -> None:
    found = await _a_pass(client)

    response = await client.post("/internal/observations", json=_body(found))

    assert response.status_code == 200
    body = response.json()
    assert body["satellite_id"] == found["satellite_id"]
    assert body["hotspot_id"] == found["hotspot_id"]
    assert body["sensor_type"] == found["sensor_type"]
    assert body["captured_at_min"] == found["start_min"]
    assert body["mission_id"] is None
    assert body["observation_id"] is None
    assert body["simulated"] is True
    assert body["persisted"] is False
    assert 0 <= body["confidence"] <= 1
    assert body["data_size_mb"] > 0
    assert -90 <= body["footprint_lat"] <= 90
    assert -180 <= body["footprint_lon"] <= 180


async def test_mission_id_is_optional(client: httpx.AsyncClient) -> None:
    found = await _a_pass(client)

    response = await client.post("/internal/observations", json=_body(found))

    assert response.status_code == 200
    assert response.json()["mission_id"] is None


@pytest.mark.parametrize(
    ("satellite_id", "keys"),
    [
        (1, {"smoke_visible", "resolution_m"}),
        (2, {"burn_area_km2"}),
        (3, {"brightness_k"}),
        (4, {"cloud_cover_pct", "wind_kph", "wind_dir_deg"}),
    ],
)
async def test_reading_has_the_shape_of_the_sensor_on_board(
    client: httpx.AsyncClient, satellite_id: int, keys: set[str]
) -> None:
    found = await _a_pass(client, satellite_id)

    body = (await client.post("/internal/observations", json=_body(found))).json()

    assert set(body["reading"]) == keys


async def test_same_satellite_hotspot_and_time_give_the_same_reading(
    client: httpx.AsyncClient,
) -> None:
    found = await _a_pass(client)

    first = (await client.post("/internal/observations", json=_body(found))).json()
    second = (await client.post("/internal/observations", json=_body(found))).json()

    assert first == second


async def test_capture_outside_the_footprint_is_refused(client: httpx.AsyncClient) -> None:
    found = await _a_pass(client)

    response = await client.post(
        "/internal/observations", json=_body(found, at_min=found["end_min"] + 30)
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "hotspot_not_in_footprint"
    assert "footprint" in error["message"]


async def test_capture_with_low_battery_is_refused(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    found = await _a_pass(client)
    await session.execute(
        update(Satellite).where(Satellite.id == found["satellite_id"]).values(battery_pct=10.0)
    )
    await session.commit()

    response = await client.post("/internal/observations", json=_body(found))

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "satellite_cannot_capture"
    assert "battery" in error["message"]


async def test_capture_with_full_storage_is_refused(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    found = await _a_pass(client)
    await session.execute(
        update(Satellite).where(Satellite.id == found["satellite_id"]).values(storage_pct=100.0)
    )
    await session.commit()

    response = await client.post("/internal/observations", json=_body(found))

    assert response.status_code == 409
    assert "storage is full" in response.json()["error"]["message"]


async def test_capture_by_an_offline_satellite_is_refused(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    found = await _a_pass(client)
    await session.execute(
        update(Satellite)
        .where(Satellite.id == found["satellite_id"])
        .values(status=SatelliteStatus.OFFLINE)
    )
    await session.commit()

    response = await client.post("/internal/observations", json=_body(found))

    assert response.status_code == 409
    assert "offline" in response.json()["error"]["message"]


async def test_unknown_satellite_returns_404(client: httpx.AsyncClient) -> None:
    found = await _a_pass(client)

    response = await client.post("/internal/observations", json=_body(found, satellite_id=99))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_unknown_hotspot_returns_404(client: httpx.AsyncClient) -> None:
    found = await _a_pass(client)

    response = await client.post("/internal/observations", json=_body(found, hotspot_id=99999))

    assert response.status_code == 404
    assert "Hotspot 99999" in response.json()["error"]["message"]


async def _a_mission(session: AsyncSession, status: MissionStatus) -> int:
    mission = Mission(objective="Watch.", region_bbox=WORLD_LAND, status=status)
    session.add(mission)
    await session.commit()
    return mission.id


class TestWithAMission:
    async def test_a_capture_with_a_mission_is_stored_and_charged(
        self, client: httpx.AsyncClient, session: AsyncSession
    ) -> None:
        found = await _a_pass(client, 3)
        mission_id = await _a_mission(session, MissionStatus.EXECUTING)

        response = await client.post(
            "/internal/observations", json=_body(found, mission_id=mission_id)
        )

        assert response.status_code == 200
        body = response.json()
        assert body["persisted"] is True
        assert body["observation_id"] is not None
        assert body["mission_id"] == mission_id
        assert body["simulated"] is True
        stored = await session.get(Observation, body["observation_id"])
        assert stored is not None
        assert stored.reading == body["reading"]
        battery = (
            await session.execute(select(Satellite.battery_pct).where(Satellite.id == 3))
        ).scalar_one()
        assert battery == 97.0

    async def test_the_same_capture_twice_is_stored_and_charged_once(
        self, client: httpx.AsyncClient, session: AsyncSession
    ) -> None:
        found = await _a_pass(client, 3)
        mission_id = await _a_mission(session, MissionStatus.EXECUTING)
        body = _body(found, mission_id=mission_id)

        first = (await client.post("/internal/observations", json=body)).json()
        second = (await client.post("/internal/observations", json=body)).json()

        assert second["observation_id"] == first["observation_id"]
        count = (await session.execute(select(func.count()).select_from(Observation))).scalar_one()
        assert count == 1

    async def test_a_mission_that_is_not_executing_cannot_store_a_capture(
        self, client: httpx.AsyncClient, session: AsyncSession
    ) -> None:
        found = await _a_pass(client)
        mission_id = await _a_mission(session, MissionStatus.AWAITING_APPROVAL)

        response = await client.post(
            "/internal/observations", json=_body(found, mission_id=mission_id)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "mission_not_executing"

    async def test_an_unknown_mission_returns_404(self, client: httpx.AsyncClient) -> None:
        found = await _a_pass(client)

        response = await client.post("/internal/observations", json=_body(found, mission_id=999))

        assert response.status_code == 404
        assert "Mission 999" in response.json()["error"]["message"]
