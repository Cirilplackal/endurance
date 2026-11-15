"""Integration tests for GET /fleet and GET /fleet/{id} against a seeded Postgres database."""

from typing import Any

import httpx
import pytest

from tests.integration.api.conftest import CLOCK_STEP_S


def _positions(body: dict[str, Any]) -> list[dict[str, float]]:
    return [satellite["position"] for satellite in body["satellites"]]


async def test_fleet_returns_four_satellites(client: httpx.AsyncClient) -> None:
    response = await client.get("/fleet")

    assert response.status_code == 200
    assert [s["name"] for s in response.json()["satellites"]] == [
        "ORION",
        "TARS",
        "PEGASUS",
        "OBLIVION",
    ]


async def test_fleet_positions_differ_between_calls_seconds_apart(
    client: httpx.AsyncClient,
) -> None:
    first = (await client.get("/fleet")).json()
    second = (await client.get("/fleet")).json()

    assert second["sim_time_min"] - first["sim_time_min"] == CLOCK_STEP_S
    assert all(a != b for a, b in zip(_positions(first), _positions(second), strict=True))


async def test_fleet_at_zero_always_returns_the_same_positions(client: httpx.AsyncClient) -> None:
    first = (await client.get("/fleet", params={"at": 0})).json()
    second = (await client.get("/fleet", params={"at": 0})).json()

    assert first["sim_time_min"] == 0
    assert _positions(first) == _positions(second)


async def test_fleet_at_zero_puts_orion_over_its_ascending_node(client: httpx.AsyncClient) -> None:
    body = (await client.get("/fleet", params={"at": 0})).json()

    orion = body["satellites"][0]["position"]
    assert (orion["lat_deg"], orion["lon_deg"]) == pytest.approx((0.0, 0.0))


async def test_fleet_carries_orbital_elements_and_resources(client: httpx.AsyncClient) -> None:
    tars = (await client.get("/fleet", params={"at": 0})).json()["satellites"][1]

    expected = {
        "callsign": "TRS-02",
        "sensor_type": "radar",
        "status": "available",
        "inclination_deg": 72,
        "raan_deg": 45,
        "period_min": 98,
        "phase_rad": 1.6,
        "battery_pct": 100,
        "storage_pct": 0,
    }
    assert {key: tars[key] for key in expected} == expected


async def test_fleet_response_and_each_satellite_are_labelled_simulated(
    client: httpx.AsyncClient,
) -> None:
    body = (await client.get("/fleet")).json()

    assert body["simulated"] is True
    assert all(satellite["simulated"] is True for satellite in body["satellites"])


async def test_fleet_satellite_returns_one_satellite_labelled_simulated(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/fleet/3", params={"at": 0})

    body = response.json()
    assert response.status_code == 200
    assert (body["name"], body["sim_time_min"], body["simulated"]) == ("PEGASUS", 0, True)


async def test_fleet_satellite_position_matches_fleet_listing(client: httpx.AsyncClient) -> None:
    one = (await client.get("/fleet/2", params={"at": 250.5})).json()
    fleet = (await client.get("/fleet", params={"at": 250.5})).json()

    assert one["position"] == fleet["satellites"][1]["position"]


async def test_fleet_satellite_uses_current_sim_time_without_at(client: httpx.AsyncClient) -> None:
    first = (await client.get("/fleet/1")).json()
    second = (await client.get("/fleet/1")).json()

    assert first["position"] != second["position"]


async def test_unknown_satellite_returns_404_in_common_error_format(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/fleet/99")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Satellite 99 does not exist."}
    }
