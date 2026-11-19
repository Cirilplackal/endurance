"""Tests for the mission event channel and the snapshot, with no database."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.mcp.client import CallRecord
from app.models import Mission
from app.schemas.audit import AuditEventRead, AuditKind
from app.schemas.mission import MissionStatus
from app.schemas.observation import ObservationRead
from app.services.mission_events import (
    MissionEvent,
    MissionEvents,
    current_mission_id,
    snapshot_events,
)

NOW = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
PLAN = {
    "assignments": [
        {"satellite_id": 3, "hotspot_id": 7, "start_min": 10.0, "reason": "Thermal."},
        {"satellite_id": 1, "hotspot_id": 7, "start_min": 20.0, "reason": "Optical."},
    ],
    "summary": "Two looks.",
    "planner": "llm",
}
SAFETY = {"passed": True, "issues": []}


def mission(status: MissionStatus, **columns: object) -> Mission:
    values: dict[str, object] = {
        "id": 8,
        "objective": "Watch.",
        "region_bbox": [0, 0, 1, 1],
        "status": status,
        "updated_at": NOW,
        "plan": None,
        "safety": None,
        "report": None,
        "error": None,
    }
    return Mission(**(values | columns))


def capture(observation_id: int, at_min: float = 10.0) -> ObservationRead:
    return ObservationRead(
        id=observation_id,
        mission_id=8,
        satellite_id=3,
        callsign="PGS-03",
        sensor_type="thermal",
        hotspot_id=7,
        hotspot_lat=40.0,
        hotspot_lon=-122.0,
        captured_at_min=at_min,
        footprint_lat=40.1,
        footprint_lon=-122.1,
        reading={"brightness_k": 350.0},
        confidence=0.6,
        data_size_mb=40.0,
        created_at=NOW,
    )


def types(events: list[MissionEvent]) -> list[str]:
    return [e.type for e in events]


class TestAnEvent:
    def test_it_is_sent_as_type_time_and_data(self) -> None:
        event = MissionEvent("status_changed", {"status": "planning"}, NOW)

        assert event.as_json() == {
            "type": "status_changed",
            "at": "2026-11-17T12:00:00+00:00",
            "data": {"status": "planning"},
        }

    @pytest.mark.parametrize(
        ("event", "key"),
        [
            (MissionEvent("status_changed", {"status": "planning"}), "status:planning"),
            (MissionEvent("capture", {"observation": {"id": 5}}), "capture:5"),
            (MissionEvent("plan_ready", {}), "plan_ready"),
            (MissionEvent("awaiting_approval", {}), "awaiting_approval"),
            (MissionEvent("report_ready", {}), "report_ready"),
            (MissionEvent("error", {}), "error"),
            # Steps and tool calls are told apart by the time they happened, which the live event
            # and its audit row share.
            (
                MissionEvent("agent_step", {"step": "execute"}, NOW),
                "step:2026-11-17T12:00:00+00:00:execute",
            ),
            (
                MissionEvent("tool_call", {"tool": "find_passes"}, NOW),
                "tool:2026-11-17T12:00:00+00:00:find_passes",
            ),
        ],
    )
    def test_it_has_a_key_that_says_what_happened_and_when(
        self, event: MissionEvent, key: str | None
    ) -> None:
        assert event.key == key

    @pytest.mark.parametrize("status", ["completed", "rejected", "failed"])
    def test_a_terminal_status_ends_the_stream(self, status: str) -> None:
        assert MissionEvent("status_changed", {"status": status}).ends_the_stream

    @pytest.mark.parametrize("status", ["planning", "awaiting_approval", "executing"])
    def test_another_status_does_not(self, status: str) -> None:
        assert not MissionEvent("status_changed", {"status": status}).ends_the_stream

    def test_no_other_event_ends_the_stream(self) -> None:
        assert not MissionEvent("report_ready", {}).ends_the_stream
        assert not MissionEvent("error", {}).ends_the_stream


class TestTheChannel:
    async def test_a_subscriber_receives_what_is_published_to_its_mission(self) -> None:
        events = MissionEvents()

        with events.subscribe(8) as queue:
            events.publish(8, "status_changed", {"status": "planning"})

            event = queue.get_nowait()

        assert (event.type, event.data) == ("status_changed", {"status": "planning"})

    async def test_it_does_not_receive_another_missions_events(self) -> None:
        events = MissionEvents()

        with events.subscribe(8) as queue:
            events.publish(9, "status_changed", {"status": "planning"})

            assert queue.empty()

    async def test_two_subscribers_each_receive_every_event_in_order(self) -> None:
        events = MissionEvents()

        with events.subscribe(8) as first, events.subscribe(8) as second:
            for step in ("one", "two", "three"):
                events.publish(8, "agent_step", {"step": step})

            for queue in (first, second):
                assert [queue.get_nowait().data["step"] for _ in range(3)] == [
                    "one",
                    "two",
                    "three",
                ]

    async def test_an_event_published_before_subscribing_is_not_replayed(self) -> None:
        events = MissionEvents()
        events.publish(8, "agent_step", {"step": "early"})

        with events.subscribe(8) as queue:
            assert queue.empty()

    async def test_leaving_the_block_unsubscribes_and_forgets_an_empty_mission(self) -> None:
        events = MissionEvents()

        with events.subscribe(8):
            assert events.subscribers(8) == 1
        events.publish(8, "agent_step", {})

        assert events.subscribers(8) == 0
        assert events._queues == {}

    async def test_publishing_with_nobody_listening_is_fine(self) -> None:
        MissionEvents().publish(8, "error", {"message": "x"})


class TestToolCalls:
    def record(self, tool: str = "find_passes") -> CallRecord:
        return CallRecord(
            tool=tool, arguments='{"window_min":1440}', duration_ms=12.345, outcome="ok"
        )

    async def test_a_call_made_during_a_mission_run_is_published_to_that_mission(self) -> None:
        events = MissionEvents()
        token = current_mission_id.set(8)
        try:
            with events.subscribe(8) as queue:
                events.record_tool_call(self.record())
                event = queue.get_nowait()
        finally:
            current_mission_id.reset(token)

        assert event.type == "tool_call"
        assert event.data == {
            "tool": "find_passes",
            "arguments": '{"window_min":1440}',
            "duration_ms": 12.3,
            "outcome": "ok",
        }

    async def test_a_call_made_outside_any_mission_is_not_published(self) -> None:
        events = MissionEvents()

        with events.subscribe(8) as queue:
            events.record_tool_call(self.record())

            assert queue.empty()


class TestTheSnapshot:
    def test_a_mission_still_planning_has_only_its_status(self) -> None:
        events = snapshot_events(mission(MissionStatus.PLANNING), [])

        assert types(events) == ["status_changed"]
        assert events[0].data == {"status": "planning"}

    def test_a_mission_awaiting_approval_has_its_plan_and_the_wait_then_the_status(self) -> None:
        events = snapshot_events(
            mission(MissionStatus.AWAITING_APPROVAL, plan=PLAN, safety=SAFETY), []
        )

        assert types(events) == ["plan_ready", "awaiting_approval", "status_changed"]
        assert events[0].data == {"plan": PLAN, "safety": SAFETY}
        assert events[1].data == {"assignments": 2}

    def test_an_executing_mission_adds_its_captures_in_the_order_given(self) -> None:
        events = snapshot_events(
            mission(MissionStatus.EXECUTING, plan=PLAN, safety=SAFETY),
            [capture(1), capture(2, 20.0)],
        )

        assert types(events) == ["plan_ready", "capture", "capture", "status_changed"]
        assert [e.data["observation"]["id"] for e in events[1:3]] == [1, 2]
        assert events[1].data["observation"]["callsign"] == "PGS-03"

    def test_a_completed_mission_ends_with_its_report_then_its_status(self) -> None:
        report = {"summary": "2 of 2 planned captures stored; 0 skipped.", "observations": 2}
        events = snapshot_events(
            mission(MissionStatus.COMPLETED, plan=PLAN, safety=SAFETY, report=report),
            [capture(1), capture(2)],
        )

        assert types(events) == [
            "plan_ready",
            "capture",
            "capture",
            "report_ready",
            "status_changed",
        ]
        assert events[-1].ends_the_stream

    def test_a_failed_mission_says_why_before_its_status(self) -> None:
        events = snapshot_events(mission(MissionStatus.FAILED, error="No pass in this region."), [])

        assert types(events) == ["error", "status_changed"]
        assert events[0].data == {"message": "No pass in this region."}
        assert events[-1].ends_the_stream

    def test_a_rejected_mission_has_its_plan_and_its_status(self) -> None:
        events = snapshot_events(mission(MissionStatus.REJECTED, plan=PLAN, safety=SAFETY), [])

        assert types(events) == ["plan_ready", "status_changed"]
        assert events[-1].ends_the_stream

    def test_the_events_carry_the_times_stored_in_the_database(self) -> None:
        events = snapshot_events(mission(MissionStatus.PLANNING), [])

        assert events[0].at == NOW

    def test_agent_steps_and_tool_calls_are_never_in_a_snapshot(self) -> None:
        events = snapshot_events(
            mission(MissionStatus.COMPLETED, plan=PLAN, safety=SAFETY, report={"summary": "x"}),
            [capture(1)],
        )

        assert not {"agent_step", "tool_call"} & set(types(events))


def audit(
    event_id: int,
    kind: str,
    actor: str,
    at_s: int,
    text: str = "x",
    **payload: object,
) -> AuditEventRead:
    """An audit event `at_s` seconds after NOW."""
    return AuditEventRead(
        id=event_id,
        mission_id=8,
        kind=AuditKind(kind),
        actor=actor,
        summary=text,
        payload=dict(payload),
        created_at=NOW + timedelta(seconds=at_s),
    )


def status_change(event_id: int, at_s: int, before: str, after: str) -> AuditEventRead:
    return audit(event_id, "state_change", "system", at_s, "", **{"from": before, "to": after})


def step(event_id: int, at_s: int, node: str = "planner_allocate") -> AuditEventRead:
    return audit(
        event_id,
        "agent_step",
        "planner",
        at_s,
        "done",
        step=node,
        summary="A plan.",
        duration_ms=5.0,
    )


class TestSnapshotFromTheAuditTrail:
    def test_the_audited_steps_calls_and_status_changes_come_back_as_events_in_order(self) -> None:
        trail = [
            status_change(1, 0, "draft", "planning"),
            audit(2, "tool_call", "find_passes", 1, arguments="{}", duration_ms=9.0, outcome="ok"),
            step(3, 2),
            status_change(4, 3, "planning", "rejected"),
        ]

        events = snapshot_events(mission(MissionStatus.REJECTED), [], trail)

        assert types(events) == ["status_changed", "tool_call", "agent_step", "status_changed"]
        assert events[1].data == {
            "tool": "find_passes",
            "arguments": "{}",
            "duration_ms": 9.0,
            "outcome": "ok",
        }
        assert events[2].data == {
            "agent": "planner",
            "step": "planner_allocate",
            "summary": "A plan.",
            "duration_ms": 5.0,
        }
        assert events[0].data == {"status": "planning", "previous": "draft"}

    def test_the_whole_status_history_is_there_not_only_the_current_status(self) -> None:
        trail = [
            status_change(1, 0, "draft", "planning"),
            status_change(2, 5, "planning", "awaiting_approval"),
        ]
        waiting = mission(MissionStatus.AWAITING_APPROVAL, plan=PLAN, safety=SAFETY)

        events = snapshot_events(waiting, [], trail)

        statuses = [e.data["status"] for e in events if e.type == "status_changed"]
        assert statuses == ["planning", "awaiting_approval"]

    def test_the_plan_and_the_wait_come_just_before_the_change_to_awaiting_approval(self) -> None:
        trail = [
            status_change(1, 0, "draft", "planning"),
            step(2, 4, "safety_validate"),
            status_change(3, 5, "planning", "awaiting_approval"),
        ]
        waiting = mission(MissionStatus.AWAITING_APPROVAL, plan=PLAN, safety=SAFETY)

        events = snapshot_events(waiting, [], trail)

        assert types(events) == [
            "status_changed",
            "agent_step",
            "plan_ready",
            "awaiting_approval",
            "status_changed",
        ]

    def test_the_report_comes_just_before_the_change_to_completed(self) -> None:
        trail = [
            status_change(1, 0, "draft", "planning"),
            status_change(2, 5, "planning", "awaiting_approval"),
            status_change(3, 6, "awaiting_approval", "executing"),
            step(4, 8, "commander_report"),
            status_change(5, 9, "executing", "completed"),
        ]
        done = mission(MissionStatus.COMPLETED, plan=PLAN, safety=SAFETY, report={"summary": "x"})

        events = snapshot_events(done, [], trail)

        assert types(events)[-3:] == ["agent_step", "report_ready", "status_changed"]

    def test_captures_sit_among_the_audit_events_by_the_time_they_were_stored(self) -> None:
        trail = [
            status_change(1, 6, "awaiting_approval", "executing"),
            status_change(2, 9, "executing", "completed"),
        ]
        stored = capture(5).model_copy(update={"created_at": NOW + timedelta(seconds=7)})

        events = snapshot_events(mission(MissionStatus.COMPLETED), [stored], trail)

        assert types(events) == ["status_changed", "capture", "status_changed"]

    def test_a_decision_and_a_skipped_capture_are_audited_but_are_not_stream_events(self) -> None:
        trail = [
            status_change(1, 0, "draft", "planning"),
            audit(2, "human_decision", "operator", 1, "Approved.", decision="approve"),
            audit(3, "error", "executor", 2, "offline", scope="skipped_capture"),
        ]

        events = snapshot_events(mission(MissionStatus.PLANNING), [], trail)

        assert types(events) == ["status_changed"]

    def test_a_failure_is_an_error_event_before_the_failed_status(self) -> None:
        trail = [
            status_change(1, 0, "draft", "planning"),
            audit(2, "error", "system", 1, "No pass.", scope="mission"),
            status_change(3, 1, "planning", "failed"),
        ]

        events = snapshot_events(mission(MissionStatus.FAILED, error="No pass."), [], trail)

        assert types(events) == ["status_changed", "error", "status_changed"]
        assert events[1].data == {"message": "No pass."}

    def test_the_current_status_is_last_even_if_the_audit_row_for_it_was_lost(self) -> None:
        trail = [status_change(1, 0, "draft", "planning")]

        events = snapshot_events(mission(MissionStatus.EXECUTING), [], trail)

        assert (events[-1].type, events[-1].data["status"]) == ("status_changed", "executing")

    def test_a_mission_from_before_the_audit_trail_has_only_what_its_rows_say(self) -> None:
        done = mission(MissionStatus.COMPLETED, plan=PLAN, safety=SAFETY, report={"summary": "x"})

        events = snapshot_events(done, [capture(1)])

        assert types(events) == ["plan_ready", "capture", "report_ready", "status_changed"]

    def test_an_audit_step_and_the_live_event_of_the_same_happening_share_a_key(self) -> None:
        from_audit = snapshot_events(mission(MissionStatus.PLANNING), [], [step(1, 2)])[0]
        live = MissionEvent("agent_step", {"step": "planner_allocate"}, NOW + timedelta(seconds=2))

        assert from_audit.key == live.key


class FakeAudit:
    """Notes what is recorded, and answers with a fixed time."""

    def __init__(self) -> None:
        self.recorded: list[dict[str, Any]] = []

    def record(
        self,
        mission_id: int,
        kind: AuditKind,
        actor: str,
        summary: str,
        payload: dict[str, Any] | None = None,
        at: datetime | None = None,
    ) -> datetime:
        self.recorded.append(
            {"mission_id": mission_id, "kind": kind, "actor": actor, "payload": payload}
        )
        return NOW


class TestToolCallsAreAudited:
    async def test_a_tool_call_is_recorded_and_published_with_the_same_time(self) -> None:
        fake = FakeAudit()
        events = MissionEvents(fake)  # type: ignore[arg-type]
        token = current_mission_id.set(8)
        try:
            with events.subscribe(8) as queue:
                events.record_tool_call(CallRecord("find_passes", "{}", 12.34, "ok", attempts=2))
                event = queue.get_nowait()
        finally:
            current_mission_id.reset(token)

        assert event.at == NOW
        recorded = fake.recorded[0]
        assert (recorded["mission_id"], recorded["actor"]) == (8, "find_passes")
        assert recorded["kind"] is AuditKind.TOOL_CALL
        assert recorded["payload"]["attempts"] == 2

    async def test_a_call_made_outside_a_mission_is_not_audited(self) -> None:
        fake = FakeAudit()

        MissionEvents(fake).record_tool_call(CallRecord("find_passes", "{}", 1.0, "ok"))  # type: ignore[arg-type]

        assert fake.recorded == []
