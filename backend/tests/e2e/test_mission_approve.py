"""End to end: a mission is created, planned, approved, executed and reported, offline.

Everything is real except the model, which is the app's own `LLM_PROVIDER=fake`.
"""

import httpx
from fastapi import FastAPI

from app.llm.fake import FakeProvider
from tests.e2e.helpers import audit_kinds, decide, plan, resources, stored_observations
from tests.integration.api.test_mission_execution import open_chain


async def test_an_approved_mission_runs_from_objective_to_report(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url, provider=FakeProvider()) as chain:
        before = await resources(chain)

        # 1. Plan: agents parse the objective and choose passes through the MCP tools.
        planned = await plan(client, chain)
        assert planned["status"] == "awaiting_approval", planned
        assert planned["safety"]["passed"] is True
        # The fake model's picks were valid, so the plan is the model's, not the fallback.
        assert planned["plan"]["planner"] == "llm"
        assignments = planned["plan"]["assignments"]
        assert assignments

        # 2. Approve: the run continues through execute and the report.
        final = await decide(client, chain, planned["id"], "approve")
        assert final["status"] == "completed", final

        # 3. One stored, simulated observation per successful assignment.
        observations = await stored_observations(chain, planned["id"])
        report = final["report"]
        assert len(observations) == report["observations"] == len(assignments) - report["skipped"]
        assert all(row.simulated for row in observations)

        # 4. Every satellite that captured spent battery and storage.
        after = await resources(chain)
        for satellite_id in {row.satellite_id for row in observations}:
            assert after[satellite_id][1] > before[satellite_id][1]

        # 5. A report with facts and a narrative, and an audit trail of every kind of step.
        assert report["facts"]["targets"]
        assert report["narrative"]["source"] == "llm"
        assert {"agent_step", "tool_call", "human_decision", "state_change"} <= set(
            await audit_kinds(client, planned["id"])
        )
