"""Integration tests for /missions: real Postgres, the real agents, a fake model and fake tools."""

import asyncio
import json
from typing import Any

import httpx
import pytest

from app.agents.nodes import build_nodes
from app.orchestration.graph import GraphNodes
from app.services.mission_runner import MissionRunner
from tests.factories import FakeProvider, FakeTools, recording_nodes
from tests.integration.api.conftest import CAPABILITIES, PICKS

REGION = [-123.5, 38.5, -120.5, 41.5]
BODY: dict[str, Any] = {"objective": "Watch the fire near Redding.", "region_bbox": REGION}


async def create(client: httpx.AsyncClient, **overrides: Any) -> dict[str, Any]:
    response = await client.post("/missions", json={**BODY, **overrides})
    assert response.status_code == 202, response.text
    created: dict[str, Any] = response.json()
    return created


async def plan(client: httpx.AsyncClient, runner: MissionRunner) -> dict[str, Any]:
    """Create a mission and wait until its graph stops at the approval pause."""
    created = await create(client)
    await runner.wait()
    return created


async def read(client: httpx.AsyncClient, mission_id: int) -> dict[str, Any]:
    response = await client.get(f"/missions/{mission_id}")
    assert response.status_code == 200
    mission: dict[str, Any] = response.json()
    return mission


def decide(
    client: httpx.AsyncClient, mission_id: int, decision: str, note: str | None = None
) -> Any:
    body: dict[str, Any] = {"decision": decision}
    if note is not None:
        body["note"] = note
    return client.post(f"/missions/{mission_id}/decision", json=body)


class TestCreate:
    async def test_it_stores_the_mission_and_answers_202_with_it_in_planning(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        response = await client.post("/missions", json=BODY)

        assert response.status_code == 202
        mission = response.json()
        assert mission["status"] == "planning"
        assert mission["objective"] == "Watch the fire near Redding."
        assert mission["region_bbox"] == REGION
        assert mission["priority"] == "normal"
        assert mission["simulated"] is True
        assert mission["spec"] is None
        assert mission["error"] is None
        await mission_runner.wait()

    async def test_the_priority_the_operator_chose_is_kept(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        mission = await create(client, priority="high", objective="  Urgent fire.  ")

        assert mission["priority"] == "high"
        assert mission["objective"] == "Urgent fire."
        await mission_runner.wait()

    async def test_each_mission_gets_its_own_id(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        first, second = await create(client), await create(client)

        assert first["id"] != second["id"]
        await mission_runner.wait()

    @pytest.mark.parametrize(
        "body",
        [
            {"region_bbox": REGION},
            {"objective": "   ", "region_bbox": REGION},
            {"objective": "x" * 2001, "region_bbox": REGION},
            {"objective": "Fire.", "region_bbox": [0, 0, 1]},
            {"objective": "Fire.", "region_bbox": [0, 10, 1, 5]},
            {"objective": "Fire.", "region_bbox": [-200, 0, 1, 5]},
            {"objective": "Fire.", "region_bbox": REGION, "priority": "urgent"},
        ],
        ids=[
            "no objective",
            "blank objective",
            "objective too long",
            "three numbers",
            "south above north",
            "longitude out of range",
            "unknown priority",
        ],
    )
    async def test_an_invalid_body_is_a_422_in_the_common_error_shape(
        self, client: httpx.AsyncClient, body: dict[str, Any]
    ) -> None:
        response = await client.post("/missions", json=body)

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"


class TestCreateReturnsAtOnce:
    @pytest.fixture
    def release(self) -> asyncio.Event:
        return asyncio.Event()

    @pytest.fixture
    def graph_nodes(self, mission_tools: FakeTools, release: asyncio.Event) -> GraphNodes:
        """Real agents, except the planner, which waits until the test lets it go."""
        real = build_nodes(FakeProvider(CAPABILITIES, PICKS), mission_tools.source)

        async def slow_planner(state: Any) -> dict[str, Any]:
            await release.wait()
            return await real.planner_allocate(state)

        return GraphNodes(
            commander_parse=real.commander_parse,
            planner_allocate=slow_planner,
            safety_validate=real.safety_validate,
        )

    async def test_the_answer_does_not_wait_for_planning(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner, release: asyncio.Event
    ) -> None:
        created = await asyncio.wait_for(create(client), timeout=5)

        assert created["status"] == "planning"
        release.set()
        await mission_runner.wait()

    async def test_the_status_moves_from_planning_to_awaiting_approval(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner, release: asyncio.Event
    ) -> None:
        created = await create(client)

        assert (await read(client, created["id"]))["status"] == "planning"
        release.set()
        await mission_runner.wait()
        awaiting = await read(client, created["id"])

        assert awaiting["status"] == "awaiting_approval"
        assert awaiting["spec"]["required_capabilities"] == ["thermal", "optical"]
        assert awaiting["plan"]["planner"] == "llm"
        assert awaiting["safety"] == {"passed": True, "issues": []}

    async def test_a_decision_while_planning_is_a_409(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner, release: asyncio.Event
    ) -> None:
        created = await create(client)

        response = await decide(client, created["id"], "approve")

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invalid_transition"
        assert "is planning" in response.json()["error"]["message"]
        release.set()
        await mission_runner.wait()


class TestRead:
    async def test_a_mission_shows_its_spec_plan_and_safety_report(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        mission = await read(client, created["id"])

        assert mission["status"] == "awaiting_approval"
        assert mission["spec"]["region_bbox"] == REGION
        assert [a["satellite_id"] for a in mission["plan"]["assignments"]] == [1, 2]
        assert mission["safety"]["passed"] is True
        assert mission["report"] is None

    async def test_an_unknown_mission_is_a_404_in_the_common_error_shape(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.get("/missions/999")

        assert response.status_code == 404
        assert response.json() == {
            "error": {"code": "not_found", "message": "Mission 999 does not exist."}
        }

    async def test_an_id_that_is_not_a_number_is_a_422(self, client: httpx.AsyncClient) -> None:
        assert (await client.get("/missions/abc")).status_code == 422

    async def test_a_failed_mission_shows_why(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner, mission_tools: FakeTools
    ) -> None:
        # Take away every pass, as a region with no fire in sight would.
        mission_tools._data["find_passes"]["passes"] = []  # noqa: SLF001
        created = await plan(client, mission_runner)

        mission = await read(client, created["id"])

        assert mission["status"] == "failed"
        assert "nothing to plan" in mission["error"]
        assert mission["plan"] is None


class TestList:
    async def test_missions_are_listed_newest_first(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        ids = [(await create(client))["id"] for _ in range(3)]
        await mission_runner.wait()

        listed = (await client.get("/missions")).json()["missions"]

        assert [m["id"] for m in listed] == ids[::-1]

    async def test_an_empty_database_lists_no_missions(self, client: httpx.AsyncClient) -> None:
        assert (await client.get("/missions")).json() == {"missions": []}

    async def test_the_limit_cuts_the_list(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        ids = [(await create(client))["id"] for _ in range(3)]
        await mission_runner.wait()

        listed = (await client.get("/missions", params={"limit": 2})).json()["missions"]

        assert [m["id"] for m in listed] == ids[:0:-1]

    @pytest.mark.parametrize("limit", ["0", "201", "x"])
    async def test_a_bad_limit_is_a_422(self, client: httpx.AsyncClient, limit: str) -> None:
        assert (await client.get("/missions", params={"limit": limit})).status_code == 422


class TestDecide:
    async def test_approve_moves_the_mission_on_and_it_completes(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        response = await decide(client, created["id"], "approve", "Go ahead.")

        assert response.status_code == 200
        assert response.json()["status"] == "executing"
        assert response.json()["decision_note"] == "Go ahead."
        await mission_runner.wait()
        final = await read(client, created["id"])
        assert final["status"] == "completed"
        assert final["report"] is not None

    async def test_reject_ends_the_mission_as_rejected_with_the_note_stored(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        response = await decide(client, created["id"], "reject", "Wrong region.")

        assert response.status_code == 200
        assert response.json()["status"] == "rejected"
        assert response.json()["decision_note"] == "Wrong region."
        await mission_runner.wait()
        final = await read(client, created["id"])
        assert final["status"] == "rejected"
        assert final["decision_note"] == "Wrong region."
        assert final["report"] is None

    async def test_a_decision_needs_no_note(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        response = await decide(client, created["id"], "approve")

        assert response.status_code == 200
        assert response.json()["decision_note"] is None
        await mission_runner.wait()

    @pytest.mark.parametrize("first", ["approve", "reject"])
    @pytest.mark.parametrize("second", ["approve", "reject"])
    async def test_a_second_decision_is_a_409(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner, first: str, second: str
    ) -> None:
        created = await plan(client, mission_runner)
        await decide(client, created["id"], first)
        await mission_runner.wait()

        response = await decide(client, created["id"], second)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invalid_transition"

    async def test_a_mission_that_has_not_been_planned_cannot_be_decided(
        self, client: httpx.AsyncClient, session: Any
    ) -> None:
        from app.models import Mission

        mission = Mission(objective="Draft.", region_bbox=REGION)
        session.add(mission)
        await session.commit()

        response = await decide(client, mission.id, "approve")

        assert response.status_code == 409
        assert "is draft" in response.json()["error"]["message"]

    async def test_an_unknown_mission_is_a_404(self, client: httpx.AsyncClient) -> None:
        response = await decide(client, 999, "approve")

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    @pytest.mark.parametrize(
        "body",
        [{}, {"decision": "maybe"}, {"decision": "approve", "note": "x" * 2001}],
        ids=["no decision", "unknown decision", "note too long"],
    )
    async def test_an_invalid_body_is_a_422(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner, body: dict[str, Any]
    ) -> None:
        created = await plan(client, mission_runner)

        response = await client.post(f"/missions/{created['id']}/decision", json=body)

        assert response.status_code == 422
        assert (await read(client, created["id"]))["status"] == "awaiting_approval"

    async def test_a_blank_note_is_stored_as_no_note(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        response = await decide(client, created["id"], "reject", "   ")

        assert response.json()["decision_note"] is None


class TestStubGraph:
    @pytest.fixture
    def graph_nodes(self) -> GraphNodes:
        return recording_nodes([])

    async def test_the_routes_work_with_any_graph_nodes(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        assert (await read(client, created["id"]))["status"] == "awaiting_approval"


def sse_events(body: str) -> list[dict[str, Any]]:
    """The events in the text of a server-sent event stream; comments and hints are skipped."""
    return [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


class TestObservations:
    async def test_an_unknown_mission_is_a_404(self, client: httpx.AsyncClient) -> None:
        response = await client.get("/missions/999/observations")

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    async def test_a_mission_that_has_not_executed_has_none(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)

        response = await client.get(f"/missions/{created['id']}/observations")

        assert response.status_code == 200
        assert response.json() == {"observations": []}


class TestEvents:
    async def test_an_unknown_mission_is_a_404_in_the_common_error_shape(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.get("/missions/999/events")

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    async def test_a_finished_mission_streams_its_snapshot_and_the_response_ends(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)
        await decide(client, created["id"], "reject", "No.")
        await mission_runner.wait()

        response = await client.get(f"/missions/{created['id']}/events")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-cache"
        assert response.text.startswith("retry: 1000\n\n")
        received = sse_events(response.text)
        # Built from the audit trail and the rows, in the order things happened.
        assert [e["type"] for e in received] == [
            "status_changed",
            "agent_step",
            "agent_step",
            "agent_step",
            "plan_ready",
            "awaiting_approval",
            "status_changed",
            "status_changed",
        ]
        statuses = [e["data"]["status"] for e in received if e["type"] == "status_changed"]
        assert statuses == ["planning", "awaiting_approval", "rejected"]
        assert received[-1]["data"] == {"status": "rejected", "previous": "awaiting_approval"}

    async def test_every_event_is_type_time_and_data(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)
        await decide(client, created["id"], "reject", None)
        await mission_runner.wait()

        received = sse_events((await client.get(f"/missions/{created['id']}/events")).text)

        for event in received:
            assert set(event) == {"type", "at", "data"}
            assert event["at"].endswith("+00:00")

    async def test_the_stream_does_not_hold_a_database_session_open(
        self, client: httpx.AsyncClient, mission_runner: MissionRunner
    ) -> None:
        created = await plan(client, mission_runner)
        await decide(client, created["id"], "reject", None)
        await mission_runner.wait()

        await client.get(f"/missions/{created['id']}/events")

        # A session left in a transaction would stop this table change from finishing.
        assert (await client.get(f"/missions/{created['id']}")).status_code == 200
