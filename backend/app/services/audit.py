"""The audit trail: one `record` call per thing that happens to a mission.

`record` never waits and never raises: it stamps the event with the time it happened and puts it
on a queue, and one background task writes the queue to `audit_events` in that order. So events
keep the order they happened in even when they are recorded from synchronous code (an MCP call
recorder), and a database that is down loses audit rows, with a log line, without stopping a
mission. `flush` waits until everything recorded so far is written.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import AuditEvent
from app.schemas.audit import AuditEventRead, AuditKind

logger = logging.getLogger(__name__)

# Longest summary stored, in characters; longer text is cut with an ellipsis.
SUMMARY_CHARS = 1000
# Longest wait for the queue at shutdown, in seconds.
CLOSE_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class _Pending:
    """An event waiting to be written."""

    mission_id: int
    kind: AuditKind
    actor: str
    summary: str
    payload: dict[str, Any]
    at: datetime


class AuditLog:
    """Records audit events for missions. Create one per app and share it."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions
        self._queue: asyncio.Queue[_Pending] | None = None
        self._writer: asyncio.Task[None] | None = None

    def record(
        self,
        mission_id: int,
        kind: AuditKind,
        actor: str,
        summary: str,
        payload: dict[str, Any] | None = None,
        at: datetime | None = None,
    ) -> datetime:
        """Record one event and return the time it is stamped with. Never waits, never raises.

        Pass the same `at` to the live event of the same happening, so a client can tell that the
        snapshot and the stream carry one event, not two.
        """
        stamp = at or datetime.now(UTC)
        try:
            queue = self._ensure_writer()
            text = summary if len(summary) <= SUMMARY_CHARS else summary[: SUMMARY_CHARS - 1] + "…"
            queue.put_nowait(_Pending(mission_id, kind, actor, text, payload or {}, stamp))
        except Exception:  # noqa: BLE001 - the audit trail must never stop a mission
            logger.exception("mission %s: could not queue an audit event (%s)", mission_id, kind)
        return stamp

    async def flush(self) -> None:
        """Wait until every event recorded so far is written, or has failed and been logged."""
        if self._queue is not None:
            await self._queue.join()

    async def close(self) -> None:
        """Write what is queued (for a few seconds at most) and stop the writer."""
        try:
            await asyncio.wait_for(self.flush(), CLOSE_TIMEOUT_S)
        except TimeoutError:
            logger.warning("audit: gave up waiting for the queue at shutdown")
        if self._writer is not None:
            self._writer.cancel()
            await asyncio.gather(self._writer, return_exceptions=True)
        self._writer = None
        self._queue = None

    def _ensure_writer(self) -> asyncio.Queue[_Pending]:
        """The queue, with its writer task running; started on first use inside the event loop."""
        if self._queue is None or self._writer is None or self._writer.done():
            self._queue = self._queue or asyncio.Queue()
            self._writer = asyncio.create_task(self._write_loop(self._queue), name="audit-writer")
        return self._queue

    async def _write_loop(self, queue: asyncio.Queue[_Pending]) -> None:
        """Write events one at a time, in the order they were recorded."""
        while True:
            item = await queue.get()
            try:
                async with self._sessions() as session:
                    session.add(
                        AuditEvent(
                            mission_id=item.mission_id,
                            kind=item.kind,
                            actor=item.actor,
                            summary=item.summary,
                            payload=item.payload,
                            created_at=item.at,
                        )
                    )
                    await session.commit()
            except Exception:  # noqa: BLE001 - lose this row, keep the mission and the next rows
                logger.exception(
                    "mission %s: could not write an audit event (%s: %s)",
                    item.mission_id,
                    item.kind,
                    item.summary[:100],
                )
            finally:
                queue.task_done()


async def list_audit_events(session: AsyncSession, mission_id: int) -> list[AuditEventRead]:
    """A mission's audit events in the order they were recorded.

    Does not check that the mission exists; an unknown mission simply has none.
    """
    rows = await session.execute(
        select(AuditEvent)
        .where(AuditEvent.mission_id == mission_id)
        .order_by(AuditEvent.id)
        .execution_options(populate_existing=True)
    )
    return [AuditEventRead.model_validate(row) for row in rows.scalars()]
