"""Integration tests for POST /internal/passes: real fleet and hotspots in Postgres."""

from typing import Any

import httpx
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Satellite
from app.schemas.satellite import SatelliteStatus
from tests.integration.api.conftest import CLOCK_STEP_S

# Around northern California and Alberta: five synthetic hotspots each.
CALIFORNIA = [-123.5, 38.5, -120.5, 41.5]
WORLD_LAND = [-180.0, -60.0, 180.0, 75.0]
OCEAN = [-40.0, -10.0, -30.0, 0.0]


async def _passes(client: httpx.AsyncClient, bbox: list[float], **extra: object) -> dict[str, Any]:
    response = await client.post("/internal/passes", json={"region_bbox": bbox, **extra})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def test_passes_over_a_fire_region_are_ordered_by_start_time(
    client: httpx.AsyncClient,
) -> None:
    body = await _passes(client, WORLD_LAND)

    starts = [p["start_min"] for p in body["passes"]]
    assert starts
    assert starts == sorted(starts)
    assert body["simulated"] is True


async def test_each_pass_carries_the_agreed_fields(client: httpx.AsyncClient) -> None:
    body = await _passes(client, WORLD_LAND)

    first = body["passes"][0]
    assert set(first) == {
        "satellite_id",
        "hotspot_id",
        "sensor_type",
        "start_min",
        "end_min",
        "min_distance_deg",
    }
    assert first["start_min"] <= first["end_min"]
    assert first["min_distance_deg"] <= 8.0


async def test_search_starts_at_the_current_sim_time(client: httpx.AsyncClient) -> None:
    body = await _passes(client, WORLD_LAND, window_min=120)

    assert body["window_min"] == 120
    assert all(body["sim_time_min"] <= p["start_min"] for p in body["passes"])
    assert all(p["end_min"] <= body["sim_time_min"] + 120 for p in body["passes"])
    assert CLOCK_STEP_S > 0


async def test_default_window_is_one_day(client: httpx.AsyncClient) -> None:
    assert (await _passes(client, CALIFORNIA))["window_min"] == 1440


async def test_region_without_hotspots_gives_no_passes(client: httpx.AsyncClient) -> None:
    assert (await _passes(client, OCEAN))["passes"] == []


async def test_offline_satellites_are_skipped(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    before = {p["satellite_id"] for p in (await _passes(client, WORLD_LAND))["passes"]}
    assert 1 in before

    await session.execute(
        update(Satellite).where(Satellite.id == 1).values(status=SatelliteStatus.OFFLINE)
    )
    await session.commit()
    after = {p["satellite_id"] for p in (await _passes(client, WORLD_LAND))["passes"]}

    assert 1 not in after
    assert after


async def test_invalid_bounding_box_returns_the_common_error_shape(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/internal/passes", json={"region_bbox": [10, 50, 20, 40]})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
