"""End to end: the backend is rebuilt while a mission waits for approval, then it is approved.

The runner, its graph, the checkpointer and the MCP connection are all closed and built again
on the same database, as after a restart. Only Postgres carries the mission across.
"""

import httpx
from fastapi import FastAPI

from app.llm.fake import FakeProvider
from tests.e2e.helpers import decide, mission, plan, stored_observations
from tests.integration.api.test_mission_execution import open_chain


async def test_a_mission_planned_before_a_restart_is_approved_and_completed_after_it(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url, provider=FakeProvider()) as before_restart:
        planned = await plan(client, before_restart)
    assert planned["status"] == "awaiting_approval", planned

    async with open_chain(app, database_url, provider=FakeProvider()) as after_restart:
        # The rebuilt backend sees the same mission, plan and pause.
        assert await mission(client, planned["id"]) == planned

        final = await decide(client, after_restart, planned["id"], "approve")

        assert final["status"] == "completed", final
        assert final["plan"] == planned["plan"]
        assert await stored_observations(after_restart, planned["id"])
