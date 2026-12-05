"""End to end: the model fails twice while planning, so the greedy plan is used and executed."""

import httpx
from fastapi import FastAPI

from tests.e2e.helpers import decide, plan, stored_observations
from tests.factories import FakeProvider
from tests.integration.api.test_mission_execution import open_chain

CAPABILITIES = '{"required_capabilities": ["thermal", "optical"]}'
NARRATIVE = '{"summary": "The fires were observed. The data is simulated.", "follow_ups": []}'


async def test_two_bad_planner_replies_give_a_greedy_plan_that_still_completes(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    # Commander, then two replies that are not JSON, then the report narrative.
    provider = FakeProvider(CAPABILITIES, "not json", "still not json", NARRATIVE)

    async with open_chain(app, database_url, provider=provider) as chain:
        planned = await plan(client, chain)

        assert planned["status"] == "awaiting_approval", planned
        assert planned["plan"]["planner"] == "greedy_fallback"
        assert planned["safety"]["passed"] is True

        final = await decide(client, chain, planned["id"], "approve")

        assert final["status"] == "completed", final
        assert await stored_observations(chain, planned["id"])
    # Every scripted reply was used: one parse, two failed plans, one narrative.
    assert len(provider.calls) == 4
