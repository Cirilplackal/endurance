"""Integration tests for GET /sim/clock through the full app with a stepping sim clock."""

import httpx

from tests.integration.api.conftest import CLOCK_STEP_S


async def test_sim_clock_advances_between_calls(client: httpx.AsyncClient) -> None:
    first = (await client.get("/sim/clock")).json()
    second = (await client.get("/sim/clock")).json()

    assert second["sim_time_min"] - first["sim_time_min"] == CLOCK_STEP_S


async def test_sim_clock_matches_the_clock_the_fleet_uses(client: httpx.AsyncClient) -> None:
    clock = (await client.get("/sim/clock")).json()
    fleet = (await client.get("/fleet")).json()

    # One more read of the stepping clock happened between the two responses.
    assert fleet["sim_time_min"] - clock["sim_time_min"] == CLOCK_STEP_S
    assert clock["speed"] == 1.0
