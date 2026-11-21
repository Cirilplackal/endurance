"""Steps the end-to-end scenarios share: create, plan, decide, and read back what was stored."""

from typing import Any

import httpx
from sqlalchemy import select

from app.models import Observation, Satellite
from tests.integration.api.test_mission_execution import Chain

# Northern California, one of the eight watched regions, as [west, south, east, north] degrees.
NORTHERN_CALIFORNIA = [-130.0, 34.0, -114.0, 46.0]
OBJECTIVE = "Find the active fires and image the smoke."


async def plan(client: httpx.AsyncClient, chain: Chain, priority: str = "normal") -> dict[str, Any]:
    """Create a mission and wait for planning to finish; return the mission as the API shows it."""
    response = await client.post(
        "/missions",
        json={"objective": OBJECTIVE, "region_bbox": NORTHERN_CALIFORNIA, "priority": priority},
    )
    assert response.status_code == 202, response.text
    await chain.runner.wait()
    return await mission(client, response.json()["id"])


async def decide(
    client: httpx.AsyncClient, chain: Chain, mission_id: int, decision: str, note: str = ""
) -> dict[str, Any]:
    """Record the operator's decision and wait for the run to end."""
    body = {"decision": decision, **({"note": note} if note else {})}
    response = await client.post(f"/missions/{mission_id}/decision", json=body)
    assert response.status_code == 200, response.text
    await chain.runner.wait()
    return await mission(client, mission_id)


async def mission(client: httpx.AsyncClient, mission_id: int) -> dict[str, Any]:
    """The mission as `GET /missions/{id}` returns it."""
    found: dict[str, Any] = (await client.get(f"/missions/{mission_id}")).json()
    return found


async def audit_kinds(client: httpx.AsyncClient, mission_id: int) -> list[str]:
    """The kind of every audit event of the mission, in order."""
    events = (await client.get(f"/missions/{mission_id}/audit")).json()["events"]
    return [event["kind"] for event in events]


async def stored_observations(chain: Chain, mission_id: int) -> list[Observation]:
    """Observation rows of the mission, in the order they were stored."""
    async with chain.sessions() as session:
        result = await session.execute(
            select(Observation).where(Observation.mission_id == mission_id).order_by(Observation.id)
        )
        return list(result.scalars())


async def resources(chain: Chain) -> dict[int, tuple[float, float]]:
    """Battery and storage of every satellite, in percent, by satellite ID."""
    async with chain.sessions() as session:
        rows = await session.execute(
            select(Satellite.id, Satellite.battery_pct, Satellite.storage_pct)
        )
        return {row.id: (row.battery_pct, row.storage_pct) for row in rows}
