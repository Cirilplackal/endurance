"""End to end: a mission is created, planned and rejected; nothing executes."""

import httpx
from fastapi import FastAPI

from app.llm.fake import FakeProvider
from tests.e2e.helpers import audit_kinds, decide, plan, resources, stored_observations
from tests.integration.api.test_mission_execution import open_chain


async def test_a_rejected_mission_ends_rejected_and_nothing_executes(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url, provider=FakeProvider()) as chain:
        before = await resources(chain)
        planned = await plan(client, chain)

        final = await decide(client, chain, planned["id"], "reject", note="Not now.")

        assert final["status"] == "rejected", final
        assert final["decision_note"] == "Not now."
        assert final["report"] is None
        assert await stored_observations(chain, planned["id"]) == []
        assert await resources(chain) == before
        kinds = await audit_kinds(client, planned["id"])
        assert "human_decision" in kinds
        # Execution records each capture as a `simulate_observation` tool call; there are none.
        events = (await client.get(f"/missions/{planned['id']}/audit")).json()["events"]
        assert not [e for e in events if e["actor"] == "simulate_observation"]
