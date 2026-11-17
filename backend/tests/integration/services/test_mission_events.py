"""Integration tests for following a mission: the real runner and Postgres, with stub nodes.

`follow` is the stream behind GET /missions/{id}/events. These tests read it directly because an
HTTP test client collects a whole response before returning it, which hides what comes when.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.mcp.client import CallRecord
from app.models import Hotspot, Mission, Observation
from app.orchestration.checkpointer import MissionCheckpointer
from app.orchestration.errors import MissionFailedError
from app.orchestration.state import MissionState
from app.schemas.hotspot import HotspotSource
from app.schemas.mission import MissionStatus
from app.services import mission_events
from app.services import observations as observations_service
from app.services.mission_events import MissionEvent, MissionEvents, current_mission_id, follow
from app.services.mission_runner import MissionRunner
from scripts.seed import load_profiles, seed_satellites
from tests.factories import recording_nodes

SessionFactory = async_sessionmaker[AsyncSession]
PLAN = {
    "assignments": [
        {"satellite_id": 3, "hotspot_id": 1, "start_min": 10.0, "reason": "Thermal."},
        {"satellite_id": 1, "hotspot_id": 1, "start_min": 20.0, "reason": "Optical."},
    ],
    "summary": "Two looks.",
    "planner": "llm",
}
# Seconds a test waits for the stream; a hang fails the test instead of the run.
LIMIT_S = 10


async def planner(state: MissionState) -> dict[str, Any]:
    return {"plan": PLAN}


async def failing(state: MissionState) -> dict[str, Any]:
    raise MissionFailedError("No pass in this region.")


@pytest.fixture
async def sessions(database_url: str) -> AsyncIterator[SessionFactory]:
    engine = create_async_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await seed_satellites(session, load_profiles(Settings(_env_file=None).data_dir))
    yield factory
    await engine.dispose()


@pytest.fixture
def events() -> MissionEvents:
    return MissionEvents()


@pytest.fixture
async def runner(
    database_url: str, sessions: SessionFactory, events: MissionEvents
) -> AsyncIterator[MissionRunner]:
    nodes = recording_nodes([], planner_allocate=planner)
    running = MissionRunner(sessions, MissionCheckpointer(database_url), nodes, events)
    yield running
    await running.close()


async def new_mission(sessions: SessionFactory) -> int:
    async with sessions() as session:
        mission = Mission(objective="Watch.", region_bbox=[0, 0, 1, 1])
        session.add(mission)
        await session.commit()
        return mission.id


def types(received: list[MissionEvent | None]) -> list[str]:
    return [e.type if e else "heartbeat" for e in received]


def keys(received: list[MissionEvent | None]) -> list[str]:
    return [e.key for e in received if e is not None and e.key is not None]


async def take(
    stream: AsyncGenerator[MissionEvent | None], count: int
) -> list[MissionEvent | None]:
    return [await asyncio.wait_for(anext(stream), LIMIT_S) for _ in range(count)]


async def rest(stream: AsyncGenerator[MissionEvent | None]) -> list[MissionEvent | None]:
    async def drain() -> list[MissionEvent | None]:
        return [event async for event in stream]

    return await asyncio.wait_for(drain(), LIMIT_S)


async def paused(runner: MissionRunner, sessions: SessionFactory) -> int:
    """A mission that has planned and is waiting for the operator."""
    mission_id = await new_mission(sessions)
    await runner.start(mission_id)
    await runner.wait()
    return mission_id


class TestConnectingMidMission:
    async def test_the_earlier_events_come_first_then_the_new_ones_in_order(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        stream = follow(mission_id, events, sessions)

        earlier = await take(stream, 3)
        await runner.resume(mission_id, "approve", "Go.")
        await runner.wait()
        later = await rest(stream)

        assert types(earlier) == ["plan_ready", "awaiting_approval", "status_changed"]
        assert earlier[-1] is not None and earlier[-1].data == {"status": "awaiting_approval"}
        assert types(later) == [
            "status_changed",
            "agent_step",
            "agent_step",
            "report_ready",
            "status_changed",
        ]
        assert [e.data["status"] for e in later if e and e.type == "status_changed"] == [
            "executing",
            "completed",
        ]

    async def test_no_event_arrives_twice(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        stream = follow(mission_id, events, sessions)
        received = await take(stream, 3)
        await runner.resume(mission_id, "approve", None)
        await runner.wait()
        received += await rest(stream)

        assert len(keys(received)) == len(set(keys(received)))

    async def test_an_event_published_while_the_snapshot_was_read_is_not_repeated(
        self,
        runner: MissionRunner,
        sessions: SessionFactory,
        events: MissionEvents,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mission_id = await paused(runner, sessions)
        real = observations_service.list_mission_observations

        async def publishing_while_reading(session: AsyncSession, mid: int) -> Any:
            # The same fact reaches the stream as an event and is in the snapshot.
            events.publish(mid, "status_changed", {"status": "awaiting_approval"})
            return await real(session, mid)

        monkeypatch.setattr(
            observations_service, "list_mission_observations", publishing_while_reading
        )
        stream = follow(mission_id, events, sessions)
        received = await take(stream, 3)
        await runner.resume(mission_id, "reject", None)
        received += await rest(stream)

        statuses = [e.data["status"] for e in received if e and e.type == "status_changed"]
        assert statuses == ["awaiting_approval", "rejected"]


class TestSeveralClients:
    async def test_two_clients_on_the_same_mission_receive_every_event(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        first, second = follow(mission_id, events, sessions), follow(mission_id, events, sessions)
        seen = [await take(first, 3), await take(second, 3)]

        await runner.resume(mission_id, "approve", None)
        await runner.wait()
        seen[0] += await rest(first)
        seen[1] += await rest(second)

        assert types(seen[0]) == types(seen[1])
        assert keys(seen[0]) == keys(seen[1])
        assert len(seen[0]) == 8
        assert events.subscribers(mission_id) == 0

    async def test_a_client_of_another_mission_receives_none_of_them(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        other = await new_mission(sessions)
        stream = follow(other, events, sessions)
        snapshot = await take(stream, 1)

        await runner.resume(mission_id, "approve", None)
        await runner.wait()

        assert types(snapshot) == ["status_changed"]
        assert events.subscribers(other) == 1
        await stream.aclose()
        assert events.subscribers(other) == 0


class TestTheEnd:
    @pytest.mark.parametrize(
        ("decision", "last"), [("approve", "completed"), ("reject", "rejected")]
    )
    async def test_the_stream_ends_after_the_terminal_status(
        self,
        runner: MissionRunner,
        sessions: SessionFactory,
        events: MissionEvents,
        decision: Any,
        last: str,
    ) -> None:
        mission_id = await paused(runner, sessions)
        stream = follow(mission_id, events, sessions)
        await take(stream, 3)
        await runner.resume(mission_id, decision, None)

        later = await rest(stream)

        assert later[-1] is not None and later[-1].data["status"] == last

    async def test_report_ready_comes_before_the_terminal_status(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        stream = follow(mission_id, events, sessions)
        await take(stream, 3)
        await runner.resume(mission_id, "approve", None)

        later = await rest(stream)

        assert types(later)[-2:] == ["report_ready", "status_changed"]

    async def test_a_finished_mission_gets_its_snapshot_and_the_stream_closes(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        await runner.resume(mission_id, "approve", None)
        await runner.wait()

        received = await rest(follow(mission_id, events, sessions))

        assert types(received) == ["plan_ready", "report_ready", "status_changed"]
        assert events.subscribers(mission_id) == 0

    async def test_a_failed_mission_says_why_and_then_ends(
        self, database_url: str, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        nodes = recording_nodes([], planner_allocate=failing)
        runner = MissionRunner(sessions, MissionCheckpointer(database_url), nodes, events)
        try:
            mission_id = await new_mission(sessions)
            stream = follow(mission_id, events, sessions)
            await take(stream, 1)
            await runner.start(mission_id)

            later = await rest(stream)
            await runner.wait()
        finally:
            await runner.close()

        assert types(later)[-2:] == ["error", "status_changed"]
        error = next(e for e in later if e and e.type == "error")
        assert error.data == {"message": "No pass in this region."}
        assert later[-1] is not None and later[-1].data["status"] == "failed"


class TestHeartbeatAndErrors:
    async def test_an_idle_stream_sends_a_heartbeat(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        stream = follow(mission_id, events, sessions, heartbeat_s=0.05)

        received = await take(stream, 5)

        assert types(received)[:3] == ["plan_ready", "awaiting_approval", "status_changed"]
        assert received[3] is None
        assert received[4] is None
        await stream.aclose()

    async def test_an_unknown_mission_is_not_found_before_anything_is_sent(
        self, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        with pytest.raises(NotFoundError, match="Mission 999"):
            await take(follow(999, events, sessions), 1)

        assert events.subscribers(999) == 0


class TestWhatTheRunPublishes:
    async def test_each_node_is_an_agent_step_with_its_agent_and_a_summary(
        self, database_url: str, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        runner = MissionRunner(
            sessions,
            MissionCheckpointer(database_url),
            recording_nodes([], planner_allocate=planner),
            events,
        )
        try:
            mission_id = await new_mission(sessions)
            with events.subscribe(mission_id) as queue:
                await runner.start(mission_id)
                await runner.wait()
                published = [queue.get_nowait() for _ in range(queue.qsize())]
        finally:
            await runner.close()

        steps = [e.data for e in published if e.type == "agent_step"]
        assert [(s["agent"], s["step"]) for s in steps] == [
            ("commander", "commander_parse"),
            ("planner", "planner_allocate"),
            ("safety", "safety_validate"),
        ]
        assert steps[0]["summary"] == "Sensors needed: thermal."
        assert steps[1]["summary"] == "llm plan with 2 assignments."
        assert steps[2]["summary"] == "Safety check passed."
        assert all(s["duration_ms"] >= 0 for s in steps)

    async def test_the_plan_is_published_once_it_has_its_safety_report(
        self, database_url: str, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        runner = MissionRunner(
            sessions,
            MissionCheckpointer(database_url),
            recording_nodes([], planner_allocate=planner),
            events,
        )
        try:
            mission_id = await new_mission(sessions)
            with events.subscribe(mission_id) as queue:
                await runner.start(mission_id)
                await runner.wait()
                published = [queue.get_nowait() for _ in range(queue.qsize())]
        finally:
            await runner.close()

        ready = [e for e in published if e.type == "plan_ready"]
        assert len(ready) == 1
        assert ready[0].data["plan"] == PLAN
        assert ready[0].data["safety"] == {"passed": True, "issues": []}
        order = types(list(published))
        assert order.index("plan_ready") < order.index("awaiting_approval")
        assert order[-1] == "status_changed"

    async def test_a_tool_call_inside_a_node_is_published_to_its_mission_only(
        self, database_url: str, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        async def calling(state: MissionState) -> dict[str, Any]:
            events.record_tool_call(
                CallRecord(tool="find_passes", arguments="{}", duration_ms=5.0, outcome="ok")
            )
            return {"plan": PLAN}

        runner = MissionRunner(
            sessions,
            MissionCheckpointer(database_url),
            recording_nodes([], planner_allocate=calling),
            events,
        )
        try:
            mine, other = await new_mission(sessions), await new_mission(sessions)
            with events.subscribe(mine) as mine_queue, events.subscribe(other) as other_queue:
                await runner.start(mine)
                await runner.wait()
                mine_events = [mine_queue.get_nowait() for _ in range(mine_queue.qsize())]
                other_count = other_queue.qsize()
        finally:
            await runner.close()

        calls = [e for e in mine_events if e.type == "tool_call"]
        assert [c.data["tool"] for c in calls] == ["find_passes"]
        assert other_count == 0
        # The run resets the marker when it ends: later calls are nobody's.
        assert current_mission_id.get() is None

    async def test_captures_in_the_snapshot_come_from_the_database(
        self, runner: MissionRunner, sessions: SessionFactory, events: MissionEvents
    ) -> None:
        mission_id = await paused(runner, sessions)
        async with sessions() as session:
            hotspot = Hotspot(
                lat=40.0,
                lon=-122.0,
                brightness_k=350.0,
                confidence=0.8,
                detected_at=mission_events._now(),
                source=HotspotSource.SYNTHETIC,
                retrieved_at=mission_events._now(),
                simulated=True,
            )
            session.add(hotspot)
            await session.commit()
            for at_min in (20.0, 10.0):
                session.add(
                    Observation(
                        mission_id=mission_id,
                        satellite_id=3,
                        sensor_type="thermal",
                        hotspot_id=hotspot.id,
                        captured_at_min=at_min,
                        footprint_lat=40.0,
                        footprint_lon=-122.0,
                        reading={"brightness_k": 350.0},
                        confidence=0.5,
                        data_size_mb=40.0,
                    )
                )
            await session.execute(
                update(Mission)
                .where(Mission.id == mission_id)
                .values(status=MissionStatus.EXECUTING)
            )
            await session.commit()

        received = await take(follow(mission_id, events, sessions), 4)

        assert types(received) == ["plan_ready", "capture", "capture", "status_changed"]
        captured = [e.data["observation"] for e in received if e and e.type == "capture"]
        # In time order, with the callsign and the hotspot position joined in.
        assert [c["captured_at_min"] for c in captured] == [10.0, 20.0]
        assert {c["callsign"] for c in captured} == {"PGS-03"}
        assert (captured[0]["hotspot_lat"], captured[0]["hotspot_lon"]) == (40.0, -122.0)
