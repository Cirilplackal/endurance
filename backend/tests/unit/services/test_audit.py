"""Tests for the audit log's queue: order, failure handling and flushing, with a fake database."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.models import AuditEvent
from app.schemas.audit import AuditKind
from app.services.audit import SUMMARY_CHARS, AuditLog

NOW = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)


class FakeSession:
    """Stands in for an AsyncSession: keeps what is added, and can fail on commit."""

    def __init__(self, store: list[AuditEvent], fail_on: set[str], delay_s: float) -> None:
        self._store = store
        self._fail_on = fail_on
        self._delay_s = delay_s
        self._pending: list[AuditEvent] = []

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    def add(self, row: AuditEvent) -> None:
        self._pending.append(row)

    async def commit(self) -> None:
        await asyncio.sleep(self._delay_s)
        if any(row.summary in self._fail_on for row in self._pending):
            raise ConnectionError("database is down")
        self._store.extend(self._pending)


class FakeSessions:
    """A session factory over one list of rows."""

    def __init__(self, fail_on: set[str] | None = None, delay_s: float = 0.0) -> None:
        self.rows: list[AuditEvent] = []
        self._fail_on = fail_on or set()
        self._delay_s = delay_s

    def __call__(self) -> FakeSession:
        return FakeSession(self.rows, self._fail_on, self._delay_s)


def make_log(sessions: FakeSessions) -> AuditLog:
    return AuditLog(sessions)  # type: ignore[arg-type]


async def test_events_are_written_in_the_order_they_were_recorded() -> None:
    sessions = FakeSessions(delay_s=0.001)
    log = make_log(sessions)

    for i in range(20):
        log.record(1, AuditKind.TOOL_CALL, "find_passes", f"call {i}")
    await log.flush()

    assert [row.summary for row in sessions.rows] == [f"call {i}" for i in range(20)]
    await log.close()


async def test_record_returns_at_once_and_stamps_the_time_it_was_called() -> None:
    sessions = FakeSessions(delay_s=0.05)
    log = make_log(sessions)

    stamp = log.record(1, AuditKind.STATE_CHANGE, "system", "Status draft -> planning")

    assert sessions.rows == []
    assert abs((datetime.now(UTC) - stamp).total_seconds()) < 1
    await log.flush()
    assert sessions.rows[0].created_at == stamp
    await log.close()


async def test_a_given_time_is_kept_so_a_live_event_and_its_row_share_one() -> None:
    sessions = FakeSessions()
    log = make_log(sessions)

    stamp = log.record(1, AuditKind.AGENT_STEP, "planner", "plan", at=NOW)
    await log.flush()

    assert stamp == NOW
    assert sessions.rows[0].created_at == NOW
    await log.close()


async def test_a_write_that_fails_is_logged_and_the_next_events_are_still_written(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sessions = FakeSessions(fail_on={"bad"})
    log = make_log(sessions)

    log.record(1, AuditKind.TOOL_CALL, "a", "good one")
    log.record(1, AuditKind.TOOL_CALL, "a", "bad")
    log.record(1, AuditKind.TOOL_CALL, "a", "good two")
    await log.flush()

    assert [row.summary for row in sessions.rows] == ["good one", "good two"]
    assert "could not write an audit event" in caplog.text
    await log.close()


async def test_record_never_raises_even_when_the_queue_cannot_be_used(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    log = make_log(FakeSessions())

    def broken() -> Any:
        raise RuntimeError("no queue")

    monkeypatch.setattr(log, "_ensure_writer", broken)

    stamp = log.record(1, AuditKind.ERROR, "system", "x")

    assert isinstance(stamp, datetime)
    assert "could not queue an audit event" in caplog.text


async def test_a_long_summary_is_cut() -> None:
    sessions = FakeSessions()
    log = make_log(sessions)

    log.record(1, AuditKind.ERROR, "system", "x" * (SUMMARY_CHARS + 50))
    await log.flush()

    assert len(sessions.rows[0].summary) == SUMMARY_CHARS
    assert sessions.rows[0].summary.endswith("…")
    await log.close()


async def test_flush_with_nothing_recorded_returns() -> None:
    await make_log(FakeSessions()).flush()


async def test_close_writes_what_is_queued_and_the_log_can_be_used_again() -> None:
    sessions = FakeSessions(delay_s=0.01)
    log = make_log(sessions)
    log.record(1, AuditKind.ERROR, "system", "before")

    await log.close()
    log.record(1, AuditKind.ERROR, "system", "after")
    await log.flush()

    assert [row.summary for row in sessions.rows] == ["before", "after"]
    await log.close()


async def test_the_payload_and_actor_are_stored() -> None:
    sessions = FakeSessions()
    log = make_log(sessions)

    log.record(7, AuditKind.HUMAN_DECISION, "operator", "Approved.", {"decision": "approve"}, NOW)
    await log.flush()

    row = sessions.rows[0]
    assert (row.mission_id, row.kind, row.actor, row.payload) == (
        7,
        AuditKind.HUMAN_DECISION,
        "operator",
        {"decision": "approve"},
    )
    await log.close()


def test_times_in_tests_are_aware() -> None:
    assert NOW.tzinfo is not None and NOW + timedelta(seconds=1) > NOW
