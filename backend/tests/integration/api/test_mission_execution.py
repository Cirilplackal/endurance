"""Integration test: a mission from objective to stored observations, through the real MCP chain.

The runner, the graph, the checkpointer and Postgres are real, and the agents reach the backend
only through the in-process MCP server (client, server, backend, database). Only the language
model is replaced by a fake that picks the first passes of the list.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agents.nodes import build_nodes
from app.agents.report import combine_confidence
from app.core.missions import get_mission_runner
from app.llm.provider import LLMProvider
from app.mcp.client import CallRecord
from app.models import Mission, Observation, Satellite
from app.orchestration.checkpointer import MissionCheckpointer
from app.orchestration.state import MissionState
from app.schemas.mission import MissionPlan, MissionStatus
from app.schemas.satellite import SatelliteStatus
from app.services.audit import AuditLog
from app.services.mission_events import MissionEvents, follow
from app.services.mission_report import load_report_records
from app.services.mission_runner import MissionRunner
from tests.factories import FakeProvider
from tests.integration.api.test_mcp_chain import connected
from tests.integration.services.test_mission_events import rest, take

WORLD_LAND = [-180.0, -60.0, 180.0, 75.0]
ALL_SENSORS = '{"required_capabilities": ["thermal", "optical", "radar", "weather"]}'
# The first three passes of the list: the strongest fire seen by up to three satellites.
PICKS = (
    '{"picks": [{"pass_number": 1, "reason": "First."}, {"pass_number": 2, "reason": "Second."},'
    ' {"pass_number": 3, "reason": "Third."}], "summary": "Three looks."}'
)
# The report narrative; it has no numbers, so every figure still comes from the facts.
REPORT_REPLY = (
    '{"summary": "The strongest fire was observed by several satellites. The data is simulated.",'
    ' "follow_ups": ["Observe the fire again after the next pass."]}'
)
READING_KEYS = {
    "optical": {"smoke_visible", "resolution_m"},
    "radar": {"burn_area_km2"},
    "thermal": {"brightness_k"},
    "weather": {"cloud_cover_pct", "wind_kph", "wind_dir_deg"},
}


class Chain:
    """A runner whose agents use the real MCP chain, and what the test needs to look at."""

    runner: MissionRunner

    def __init__(self, sessions: Any, nodes: Any) -> None:
        self.nodes = nodes
        self.sessions = sessions
        # Satellite statuses seen at the moment execute started.
        self.statuses_during_execute: dict[int, SatelliteStatus] = {}
        # Every MCP call the agents made, as the client reported it.
        self.mcp_calls: list[CallRecord] = []

    async def statuses(self) -> dict[int, SatelliteStatus]:
        async with self.sessions() as session:
            rows = await session.execute(select(Satellite.id, Satellite.status))
            return {row.id: row.status for row in rows}


@asynccontextmanager
async def open_chain(
    app: FastAPI,
    database_url: str,
    report_reply: str | None = REPORT_REPLY,
    audit: AuditLog | None = None,
    provider: LLMProvider | None = None,
) -> AsyncIterator[Chain]:
    """The chain for one test. Not a fixture: the MCP session must open and close in one task.

    Without a `report_reply` the fake model has nothing left to say when the report is written,
    which the report treats as a model that cannot be used. A `provider` replaces the scripted
    replies altogether.
    """
    calls: list[CallRecord] = []
    if audit is not None:
        # A log of the test's own, for a test that needs it to fail.
        app.state.audit_log = audit
        app.state.mission_events = MissionEvents(audit)

    def record(call: CallRecord) -> None:
        """Count every MCP call, then record it as the app does."""
        calls.append(call)
        app.state.mission_events.record_tool_call(call)

    async with connected(app, record) as mcp_client:
        engine = create_async_engine(database_url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        replies = [ALL_SENSORS, PICKS, *([report_reply] if report_reply else [])]
        nodes = build_nodes(
            provider or FakeProvider(*replies),
            mcp_client.langchain_tools,
            partial(load_report_records, sessions),
        )
        watched = Chain(sessions, nodes)
        watched.mcp_calls = calls
        real_execute = nodes.execute

        async def watching_execute(state: MissionState) -> dict[str, Any]:
            watched.statuses_during_execute = await watched.statuses()
            return await real_execute(state)

        # Patched before the runner compiles its graph, which is when it takes the nodes.
        object.__setattr__(nodes, "execute", watching_execute)
        runner = MissionRunner(
            sessions,
            MissionCheckpointer(database_url),
            nodes,
            app.state.mission_events,
            app.state.audit_log,
        )
        watched.runner = runner
        await runner.prepare()
        app.dependency_overrides[get_mission_runner] = lambda: runner
        yield watched
        await runner.close()
        await engine.dispose()


async def planned(client: httpx.AsyncClient, chain: Chain) -> dict[str, Any]:
    """Create a mission and wait until it is awaiting approval."""
    response = await client.post(
        "/missions", json={"objective": "Watch the fires.", "region_bbox": WORLD_LAND}
    )
    assert response.status_code == 202
    await chain.runner.wait()
    mission: dict[str, Any] = (await client.get(f"/missions/{response.json()['id']}")).json()
    assert mission["status"] == "awaiting_approval", mission
    return mission


async def observations(chain: Chain, mission_id: int) -> list[Observation]:
    async with chain.sessions() as session:
        result = await session.execute(
            select(Observation).where(Observation.mission_id == mission_id).order_by(Observation.id)
        )
        return list(result.scalars())


async def levels(chain: Chain) -> dict[int, tuple[float, float]]:
    async with chain.sessions() as session:
        rows = await session.execute(
            select(Satellite.id, Satellite.battery_pct, Satellite.storage_pct)
        )
        return {row.id: (row.battery_pct, row.storage_pct) for row in rows}


async def approve(client: httpx.AsyncClient, chain: Chain, mission_id: int) -> dict[str, Any]:
    response = await client.post(f"/missions/{mission_id}/decision", json={"decision": "approve"})
    assert response.status_code == 200
    await chain.runner.wait()
    final: dict[str, Any] = (await client.get(f"/missions/{mission_id}")).json()
    return final


async def test_an_approved_mission_completes_with_one_observation_per_assignment(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)

        final = await approve(client, chain, mission["id"])

        assert final["status"] == "completed", final
        stored = await observations(chain, mission["id"])
        assert len(stored) == len(mission["plan"]["assignments"]) == 3
        assert final["report"]["observations"] == 3
        assert final["report"]["skipped"] == 0


async def test_each_observation_has_the_reading_for_its_sensor(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)

        await approve(client, chain, mission["id"])

        for row in await observations(chain, mission["id"]):
            assert set(row.reading) == READING_KEYS[row.sensor_type.value]
            assert 0 <= row.confidence <= 1
            assert row.data_size_mb > 0
            assert row.simulated is True


async def test_resources_equal_the_values_worked_out_by_hand(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        before = await levels(chain)

        await approve(client, chain, mission["id"])

        after = await levels(chain)
        stored = await observations(chain, mission["id"])
        # By hand, per satellite: replay its captures in time order from the levels it started with,
        # charging 3 percent battery and 5 percent storage, and recharging 0.04 percent a minute
        # between two captures (not before the first), capped at 100.
        for satellite_id, (battery, storage) in before.items():
            times = sorted(
                row.captured_at_min for row in stored if row.satellite_id == satellite_id
            )
            for index, at_min in enumerate(times):
                if index:
                    battery = min(100.0, battery + 0.04 * (at_min - times[index - 1]))
                battery -= 3.0
                storage += 5.0
            assert after[satellite_id] == pytest.approx((battery, storage))
        assert any(after[s] != before[s] for s in before)


async def test_assigned_satellites_are_tasked_during_execution_and_available_after(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        assigned = {a["satellite_id"] for a in mission["plan"]["assignments"]}
        assert (await chain.statuses()) == dict.fromkeys(range(1, 5), SatelliteStatus.AVAILABLE)

        await approve(client, chain, mission["id"])

        during = chain.statuses_during_execute
        assert {s for s, status in during.items() if status is SatelliteStatus.TASKED} == assigned
        assert (await chain.statuses()) == dict.fromkeys(range(1, 5), SatelliteStatus.AVAILABLE)


async def test_executing_the_plan_a_second_time_stores_and_charges_nothing_more(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        final = await approve(client, chain, mission["id"])
        stored = await observations(chain, mission["id"])
        charged = await levels(chain)

        # What a crash and a restart would do: the execute step runs again from the same plan.
        again = await chain.nodes.execute(
            MissionState(mission_id=mission["id"], plan=final["plan"])
        )

        assert [c["observation_id"] for c in again["execution"]["captured"]] == [
            row.id
            for row in sorted(
                stored, key=lambda r: (r.captured_at_min, r.satellite_id, r.hotspot_id)
            )
        ]
        assert len(await observations(chain, mission["id"])) == len(stored)
        assert await levels(chain) == charged


async def test_a_satellite_below_the_battery_limit_is_skipped_and_the_skip_is_recorded(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        satellites = [a["satellite_id"] for a in mission["plan"]["assignments"]]
        assert len(set(satellites)) >= 2, "the fake picks must involve two satellites"
        weak = satellites[0]
        async with chain.sessions() as session:
            await session.execute(
                update(Satellite).where(Satellite.id == weak).values(battery_pct=10.0)
            )
            await session.commit()

        final = await approve(client, chain, mission["id"])

        assert final["status"] == "completed", final
        skipped = final["report"]["facts"]["skipped"]
        assert skipped
        assert final["report"]["skipped"] == len(skipped)
        assert all(item["satellite_id"] == weak for item in skipped)
        assert all("battery" in item["reason"] for item in skipped)
        stored = await observations(chain, mission["id"])
        assert weak not in {row.satellite_id for row in stored}
        assert len(stored) + len(skipped) == len(mission["plan"]["assignments"])
        assert final["report"]["observations"] == len(stored)


async def test_a_mission_where_no_capture_succeeds_fails_and_frees_the_online_satellites(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        assigned = {a["satellite_id"] for a in mission["plan"]["assignments"]}
        async with chain.sessions() as session:
            await session.execute(
                update(Satellite)
                .where(Satellite.id.in_(assigned))
                .values(status=SatelliteStatus.OFFLINE)
            )
            await session.commit()

        final = await approve(client, chain, mission["id"])

        assert final["status"] == "failed"
        assert "No capture succeeded" in final["error"]
        assert "offline" in final["error"]
        assert await observations(chain, mission["id"]) == []
        # Offline satellites stay offline; the release touches only tasked ones.
        statuses = await chain.statuses()
        assert all(statuses[s] is SatelliteStatus.OFFLINE for s in assigned)


async def test_a_rejected_mission_never_tasks_a_satellite(
    client: httpx.AsyncClient,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)

        response = await client.post(
            f"/missions/{mission['id']}/decision", json={"decision": "reject"}
        )
        await chain.runner.wait()

        assert response.json()["status"] == "rejected"
        assert (await chain.statuses()) == dict.fromkeys(range(1, 5), SatelliteStatus.AVAILABLE)
        assert await observations(chain, mission["id"]) == []


async def test_the_plan_the_run_executed_is_the_plan_that_was_approved(
    client: httpx.AsyncClient,
    session: AsyncSession,
    app: FastAPI,
    database_url: str,
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)

        await approve(client, chain, mission["id"])

        row = (
            await session.execute(select(Mission).where(Mission.id == mission["id"]))
        ).scalar_one()
        plan = MissionPlan.model_validate(row.plan)
        stored = await observations(chain, mission["id"])
        assert {(a.satellite_id, a.hotspot_id, a.start_min) for a in plan.assignments} == {
            (o.satellite_id, o.hotspot_id, o.captured_at_min) for o in stored
        }
        assert row.status is MissionStatus.COMPLETED


async def test_each_capture_produces_one_capture_event_carrying_the_observation(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        stream = follow(mission["id"], app.state.mission_events, chain.sessions)
        await take(stream, 3)

        await client.post(f"/missions/{mission['id']}/decision", json={"decision": "approve"})
        later = await rest(stream)
        await chain.runner.wait()

        stored = await observations(chain, mission["id"])
        captured = [e.data["observation"] for e in later if e and e.type == "capture"]
        assert len(stored) == 3
        assert [c["id"] for c in captured] == [row.id for row in stored]
        assert all(c["simulated"] is True and c["mission_id"] == mission["id"] for c in captured)
        # The stream ends with the report and the terminal status, after every capture.
        kinds = [e.type for e in later if e]
        assert kinds[-2:] == ["report_ready", "status_changed"]
        assert kinds.index("report_ready") > max(
            i for i, kind in enumerate(kinds) if kind == "capture"
        )


async def test_two_clients_both_receive_every_capture(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        events = app.state.mission_events
        first = follow(mission["id"], events, chain.sessions)
        second = follow(mission["id"], events, chain.sessions)
        await take(first, 3)
        await take(second, 3)

        await client.post(f"/missions/{mission['id']}/decision", json={"decision": "approve"})
        seen = [await rest(first), await rest(second)]

        ids = [
            [e.data["observation"]["id"] for e in got if e and e.type == "capture"] for got in seen
        ]
        assert len(ids[0]) == 3
        assert ids[0] == ids[1]


async def test_the_observations_route_lists_what_was_stored_with_callsigns_and_positions(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        assert (await client.get(f"/missions/{mission['id']}/observations")).json() == {
            "observations": []
        }

        await approve(client, chain, mission["id"])
        listed = (await client.get(f"/missions/{mission['id']}/observations")).json()[
            "observations"
        ]

        stored = await observations(chain, mission["id"])
        assert [o["id"] for o in listed] == [row.id for row in stored]
        times = [o["captured_at_min"] for o in listed]
        assert times == sorted(times)
        callsigns = {1: "ORN-01", 2: "TRS-02", 3: "PGS-03", 4: "OBL-04"}
        for item in listed:
            assert item["callsign"] == callsigns[item["satellite_id"]]
            assert -90 <= item["hotspot_lat"] <= 90 and -180 <= item["hotspot_lon"] <= 180
            assert set(item["reading"]) == READING_KEYS[item["sensor_type"]]
            assert item["simulated"] is True


async def test_a_capture_event_matches_the_row_the_observations_route_returns(
    client: httpx.AsyncClient, app: FastAPI, database_url: str
) -> None:
    async with open_chain(app, database_url) as chain:
        mission = await planned(client, chain)
        stream = follow(mission["id"], app.state.mission_events, chain.sessions)
        await take(stream, 3)
        await client.post(f"/missions/{mission['id']}/decision", json={"decision": "approve"})
        later = await rest(stream)

        listed = (await client.get(f"/missions/{mission['id']}/observations")).json()[
            "observations"
        ]

        captured = [e.data["observation"] for e in later if e and e.type == "capture"]
        assert captured == listed


class TestReport:
    async def test_a_completed_mission_has_a_stored_report_with_facts_and_a_generated_narrative(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)

            final = await approve(client, chain, mission["id"])

            report = final["report"]
            assert final["status"] == "completed", final
            assert report["narrative"]["source"] == "llm"
            assert report["narrative"]["model"] == "fake:model"
            assert report["summary"] == report["narrative"]["summary"]
            facts = report["facts"]
            assert (facts["planned"], facts["captured"], facts["skipped_count"]) == (3, 3, 0)
            assert len(facts["captures"]) == 3
            assert {c["provenance"] for c in facts["captures"]} == {"simulated"}

    async def test_the_confidence_of_each_target_is_the_formula_applied_to_stored_values(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)

            final = await approve(client, chain, mission["id"])

            stored = await observations(chain, mission["id"])
            for target in final["report"]["facts"]["targets"]:
                of_target = [r.confidence for r in stored if r.hotspot_id == target["hotspot_id"]]
                assert target["captures"] == len(of_target)
                assert target["confidence"] == combine_confidence(
                    target["detection_confidence"], of_target
                )
                assert target["confidence"] >= target["detection_confidence"]

    async def test_the_report_ready_event_carries_the_stored_report(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            stream = follow(mission["id"], app.state.mission_events, chain.sessions)
            await take(stream, 3)

            await client.post(f"/missions/{mission['id']}/decision", json={"decision": "approve"})
            later = await rest(stream)
            await chain.runner.wait()

            stored = (await client.get(f"/missions/{mission['id']}")).json()["report"]
            events = [e for e in later if e and e.type == "report_ready"]
            assert [e.data["report"] for e in events] == [stored]

    async def test_a_model_that_cannot_write_gives_the_template_and_the_mission_still_completes(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url, report_reply=None) as chain:
            mission = await planned(client, chain)

            final = await approve(client, chain, mission["id"])

            narrative = final["report"]["narrative"]
            assert final["status"] == "completed", final
            assert narrative["source"] == "template"
            assert narrative["model"] is None
            assert "could not be reached" in narrative["fallback_reason"]
            assert final["report"]["summary"].startswith(
                "3 of 3 planned captures stored; 0 skipped."
            )


async def audit_of(client: httpx.AsyncClient, mission_id: int) -> list[dict[str, Any]]:
    response = await client.get(f"/missions/{mission_id}/audit")
    assert response.status_code == 200
    events: list[dict[str, Any]] = response.json()["events"]
    return events


def kinds_of(events: list[dict[str, Any]]) -> set[str]:
    return {e["kind"] for e in events}


class TestAuditTrail:
    async def test_a_completed_mission_has_an_event_of_each_of_the_four_kinds(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            final = await approve(client, chain, mission["id"])

            events = await audit_of(client, mission["id"])

            assert final["status"] == "completed", final
            assert {"agent_step", "tool_call", "human_decision", "state_change"} <= kinds_of(events)
            assert "error" not in kinds_of(events)

    async def test_the_number_of_tool_call_events_equals_the_mcp_calls_made_for_the_mission(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            await approve(client, chain, mission["id"])

            events = await audit_of(client, mission["id"])

            calls = [e for e in events if e["kind"] == "tool_call"]
            assert len(calls) == len(chain.mcp_calls) > 3
            assert sorted(e["actor"] for e in calls) == sorted(c.tool for c in chain.mcp_calls)
            assert {e["payload"]["outcome"] for e in calls} == {"ok"}
            # Three planning calls, then one capture per assignment.
            assert [c["actor"] for c in calls].count("simulate_observation") == 3

    async def test_events_come_back_in_the_order_they_happened(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            await approve(client, chain, mission["id"])

            events = await audit_of(client, mission["id"])

            assert [e["id"] for e in events] == sorted(e["id"] for e in events)
            times = [e["created_at"] for e in events]
            assert times == sorted(times)
            statuses = [e["payload"]["to"] for e in events if e["kind"] == "state_change"]
            assert statuses == ["planning", "awaiting_approval", "executing", "completed"]
            steps = [e["payload"]["step"] for e in events if e["kind"] == "agent_step"]
            assert steps == [
                "commander_parse",
                "planner_allocate",
                "safety_validate",
                "execute",
                "commander_report",
            ]
            # The decision sits between the wait for the operator and the execution.
            kinds = [e["kind"] for e in events]
            decision = kinds.index("human_decision")
            assert statuses.index("awaiting_approval") < statuses.index("executing")
            assert events[decision]["payload"]["decision"] == "approve"
            assert events[decision]["actor"] == "operator"

    async def test_an_agent_step_records_the_duration_the_model_and_retry_and_fallback(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            await approve(client, chain, mission["id"])

            events = await audit_of(client, mission["id"])

            steps = {
                e["payload"]["step"]: e["payload"] for e in events if e["kind"] == "agent_step"
            }
            assert all(p["duration_ms"] >= 0 for p in steps.values())
            for name in ("commander_parse", "planner_allocate", "commander_report"):
                assert steps[name]["model"] == "fake:model"
                assert steps[name]["llm_calls"] == 1
                assert (steps[name]["retry"], steps[name]["fallback"]) == (False, False)
            for name in ("safety_validate", "execute"):
                assert (steps[name]["model"], steps[name]["llm_calls"]) == (None, 0)

    async def test_a_rejected_mission_records_the_decision_and_note_and_no_execution(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            response = await client.post(
                f"/missions/{mission['id']}/decision",
                json={"decision": "reject", "note": "Too many satellites."},
            )
            assert response.status_code == 200
            await chain.runner.wait()

            events = await audit_of(client, mission["id"])

            decision = next(e for e in events if e["kind"] == "human_decision")
            assert decision["payload"] == {"decision": "reject", "note": "Too many satellites."}
            assert "Too many satellites." in decision["summary"]
            steps = [e["payload"]["step"] for e in events if e["kind"] == "agent_step"]
            assert "execute" not in steps and "commander_report" not in steps
            assert "simulate_observation" not in [e["actor"] for e in events]
            assert [e["payload"]["to"] for e in events if e["kind"] == "state_change"] == [
                "planning",
                "awaiting_approval",
                "rejected",
            ]

    async def test_a_skipped_capture_is_recorded_as_an_error_with_its_reason(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            weak = mission["plan"]["assignments"][0]["satellite_id"]
            async with chain.sessions() as session:
                await session.execute(
                    update(Satellite).where(Satellite.id == weak).values(battery_pct=10.0)
                )
                await session.commit()
            await approve(client, chain, mission["id"])

            events = await audit_of(client, mission["id"])

            errors = [e for e in events if e["kind"] == "error"]
            assert errors
            assert all(e["actor"] == "executor" for e in errors)
            assert all(e["payload"]["scope"] == "skipped_capture" for e in errors)
            assert all(e["payload"]["satellite_id"] == weak for e in errors)
            assert all("battery" in e["summary"] for e in errors)

    async def test_a_failed_mission_records_the_failure(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            async with chain.sessions() as session:
                await session.execute(update(Satellite).values(battery_pct=0.0))
                await session.commit()
            final = await approve(client, chain, mission["id"])

            events = await audit_of(client, mission["id"])

            assert final["status"] == "failed"
            failure = next(e for e in events if e["payload"].get("scope") == "mission")
            assert failure["kind"] == "error"
            assert failure["summary"] == final["error"]
            assert events[-1]["payload"]["to"] == "failed"

    async def test_a_failure_to_write_audit_events_is_logged_and_the_mission_still_completes(
        self,
        client: httpx.AsyncClient,
        app: FastAPI,
        database_url: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        broken_engine = create_async_engine("postgresql+asyncpg://nobody:x@localhost:1/none")
        broken = AuditLog(async_sessionmaker(broken_engine))
        async with open_chain(app, database_url, audit=broken) as chain:
            mission = await planned(client, chain)

            final = await approve(client, chain, mission["id"])
            await broken.flush()

            assert final["status"] == "completed", final
            assert "could not write an audit event" in caplog.text
        await broken.close()
        await broken_engine.dispose()

    async def test_a_client_that_connects_late_gets_the_steps_and_calls_from_the_trail(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)
            await approve(client, chain, mission["id"])

            stream = follow(
                mission["id"], app.state.mission_events, chain.sessions, audit=app.state.audit_log
            )
            late = [e async for e in stream if e is not None]

            kinds = [e.type for e in late]
            assert kinds.count("agent_step") == 5
            assert kinds.count("tool_call") == len(chain.mcp_calls)
            assert kinds.count("capture") == 3
            assert kinds[-2:] == ["report_ready", "status_changed"]
            assert [e.data["status"] for e in late if e.type == "status_changed"] == [
                "planning",
                "awaiting_approval",
                "executing",
                "completed",
            ]

    async def test_the_audit_route_answers_404_for_an_unknown_mission(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.get("/missions/999999/audit")

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    async def test_every_event_is_returned_with_its_kind_actor_summary_and_payload(
        self, client: httpx.AsyncClient, app: FastAPI, database_url: str
    ) -> None:
        async with open_chain(app, database_url) as chain:
            mission = await planned(client, chain)

            events = await audit_of(client, mission["id"])

            assert events
            for event in events:
                assert set(event) == {
                    "id",
                    "mission_id",
                    "kind",
                    "actor",
                    "summary",
                    "payload",
                    "created_at",
                }
                assert event["mission_id"] == mission["id"]
                assert event["summary"]
