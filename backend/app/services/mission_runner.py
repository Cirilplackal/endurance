"""Runs a mission's graph in the background and keeps the mission row in step with it.

PostgreSQL is the source of truth: every node's output and every status change is written to the
`missions` row as it happens, and the graph's own checkpoint lets a run continue after a restart.
"""

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any, Literal

from langgraph.types import Command, StateSnapshot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import NotFoundError
from app.models import Mission
from app.orchestration.checkpointer import MissionCheckpointer, thread_config
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import (
    AWAIT_APPROVAL,
    COMMANDER_REPORT,
    Graph,
    GraphNodes,
    build_graph,
)
from app.orchestration.state import Decision, MissionState
from app.schemas.mission import MissionStatus
from app.services.mission_states import is_terminal, transition
from app.services.satellite_tasking import (
    planned_satellite_ids,
    release_satellites,
    task_satellites,
)

logger = logging.getLogger(__name__)

# Node outputs that are stored on the mission row, one column each.
STORED_KEYS = ("spec", "plan", "safety", "report")
# The update key under which LangGraph reports that a node paused the run.
INTERRUPT_KEY = "__interrupt__"
# Missions in these statuses have a run in flight; after a crash they are continued.
RECOVERABLE_STATUSES = (MissionStatus.PLANNING, MissionStatus.EXECUTING)

OperatorDecision = Literal["approve", "reject"]


class MissionNodeError(Exception):
    """A node reported a failure by returning an `error` instead of raising."""


class MissionRunner:
    """Starts, resumes and recovers mission runs; one background task per mission."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        checkpointer: MissionCheckpointer,
        nodes: GraphNodes | None = None,
    ) -> None:
        self._sessions = session_factory
        self._checkpointer = checkpointer
        self._nodes = nodes
        self._graph: Graph | None = None
        self._tasks: dict[int, asyncio.Task[None]] = {}

    async def start(self, mission_id: int) -> None:
        """Move a draft mission to planning and run its graph in the background to the pause."""
        async with self._sessions() as session:
            mission = await self._lock(session, mission_id)
            mission.status = transition(mission.status, MissionStatus.PLANNING)
            initial = self._initial_input(mission)
            await session.commit()
        self._spawn(mission_id, self._run(mission_id, initial))

    async def resume(self, mission_id: int, decision: OperatorDecision, note: str | None) -> None:
        """Record the operator's decision and continue the paused run in the background.

        The status changes first and under a row lock, so a second decision for the same
        mission is refused with an invalid-transition error.
        """
        approved = decision == "approve"
        async with self._sessions() as session:
            mission = await self._lock(session, mission_id)
            target = MissionStatus.EXECUTING if approved else MissionStatus.REJECTED
            mission.status = transition(mission.status, target)
            mission.decision_note = note
            if approved:
                # The satellites of the plan are busy until the mission ends.
                await task_satellites(session, planned_satellite_ids(mission.plan))
            await session.commit()
        command: Command[Decision] = Command(resume=Decision(approved=approved, note=note))
        self._spawn(mission_id, self._run(mission_id, command))

    async def prepare(self) -> None:
        """Connect the checkpointer and create its tables now, so no mission waits for them.

        LangGraph creates its tables with `CREATE INDEX CONCURRENTLY`, which waits for every open
        transaction in the database. Doing it at startup keeps that wait off a mission's path.
        """
        await self._get_graph()

    async def recover(self) -> list[int]:
        """Continue every mission a crash left mid-run; return their IDs."""
        async with self._sessions() as session:
            result = await session.execute(
                select(Mission.id)
                .where(Mission.status.in_(RECOVERABLE_STATUSES))
                .order_by(Mission.id)
            )
            mission_ids = list(result.scalars())
        for mission_id in mission_ids:
            logger.info("mission %s: continuing from its checkpoint", mission_id)
            self._spawn(mission_id, self._run_recovered(mission_id))
        return mission_ids

    async def wait(self) -> None:
        """Wait until every background run has stopped, at its pause or its end."""
        while self._tasks:
            await asyncio.gather(*self._tasks.values())

    async def close(self) -> None:
        """Cancel the runs in flight (recovery will continue them) and close the checkpointer."""
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self._checkpointer.close()
        self._graph = None

    def _spawn(self, mission_id: int, work: Coroutine[Any, Any, None]) -> None:
        """Run `work` as the mission's background task."""
        task = asyncio.create_task(work, name=f"mission-{mission_id}")
        self._tasks[mission_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(mission_id, None))

    async def _get_graph(self) -> Graph:
        """The compiled graph, built once the checkpointer is connected."""
        if self._graph is None:
            self._graph = build_graph(await self._checkpointer.get(), self._nodes)
        return self._graph

    @staticmethod
    async def _lock(session: AsyncSession, mission_id: int) -> Mission:
        """Load a mission with its row locked until the transaction ends."""
        result = await session.execute(
            select(Mission).where(Mission.id == mission_id).with_for_update()
        )
        mission = result.scalar_one_or_none()
        if mission is None:
            raise NotFoundError(f"Mission {mission_id} does not exist.")
        return mission

    @staticmethod
    def _initial_input(mission: Mission) -> MissionState:
        """What the graph starts from: the operator's input, nothing the LLM produced."""
        return MissionState(
            mission_id=mission.id,
            objective=mission.objective,
            region_bbox=list(mission.region_bbox),
            priority=mission.priority,
        )

    async def _run(
        self, mission_id: int, graph_input: MissionState | Command[Decision] | None
    ) -> None:
        """Drive the graph with `graph_input`; any failure ends the mission as failed."""
        try:
            graph = await self._get_graph()
            await self._drive(graph, mission_id, graph_input)
        except Exception as exc:  # noqa: BLE001 - whatever went wrong must end in `failed`
            logger.exception("mission %s failed", mission_id)
            await self._fail(mission_id, exc)

    async def _run_recovered(self, mission_id: int) -> None:
        """Continue a mission from its checkpoint, choosing what to feed the graph."""
        try:
            graph = await self._get_graph()
            snapshot = await graph.aget_state(thread_config(mission_id))
            async with self._sessions() as session:
                mission = await self._lock(session, mission_id)
            if snapshot.values and not snapshot.next:
                await self._finish_recovered(mission, snapshot.values)
                return
            graph_input = self._recovery_input(mission, snapshot)
            await self._drive(graph, mission_id, graph_input)
        except Exception as exc:  # noqa: BLE001 - whatever went wrong must end in `failed`
            logger.exception("mission %s failed while continuing", mission_id)
            await self._fail(mission_id, exc)

    async def _finish_recovered(self, mission: Mission, values: dict[str, Any]) -> None:
        """The graph ended but the row was not told: its report is in the checkpoint."""
        if mission.status is MissionStatus.EXECUTING and "report" in values:
            await self._apply(mission.id, MissionStatus.COMPLETED, report=values["report"])
        else:
            raise RuntimeError(f"The run is over but the mission is still {mission.status.value}.")

    def _recovery_input(
        self, mission: Mission, snapshot: StateSnapshot
    ) -> MissionState | Command[Decision] | None:
        """What to feed the graph: the start again, the saved decision, or nothing to go on."""
        if not snapshot.values:
            # The crash came before the first checkpoint, so the run starts again.
            if mission.status is MissionStatus.PLANNING:
                return self._initial_input(mission)
            raise RuntimeError(
                f"No checkpoint exists for a mission that is {mission.status.value}."
            )
        if snapshot.next == (AWAIT_APPROVAL,) and mission.status is MissionStatus.EXECUTING:
            # The approval was saved on the row but the graph never received it.
            return Command(resume=Decision(approved=True, note=mission.decision_note))
        return None

    async def _drive(
        self, graph: Graph, mission_id: int, graph_input: MissionState | Command[Decision] | None
    ) -> None:
        """Stream the graph and write each step to the row, until it ends or pauses."""
        stream = graph.astream(graph_input, thread_config(mission_id), stream_mode="updates")
        async for chunk in stream:
            for node, update in chunk.items():
                if node == INTERRUPT_KEY:
                    await self._apply(mission_id, MissionStatus.AWAITING_APPROVAL)
                    logger.info("mission %s: waiting for the operator", mission_id)
                    continue
                update = update or {}
                if "error" in update:
                    raise MissionNodeError(update["error"])
                stored = {key: update[key] for key in STORED_KEYS if key in update}
                finished = node == COMMANDER_REPORT
                await self._apply(
                    mission_id, MissionStatus.COMPLETED if finished else None, **stored
                )
                logger.info("mission %s: %s done", mission_id, node)

    async def _apply(
        self, mission_id: int, status: MissionStatus | None = None, **columns: Any
    ) -> None:
        """Write node output and, if given, a checked status change in one transaction."""
        if status is None and not columns:
            return
        async with self._sessions() as session:
            mission = await self._lock(session, mission_id)
            if status is not None:
                mission.status = transition(mission.status, status)
            for name, value in columns.items():
                setattr(mission, name, value)
            if status is MissionStatus.COMPLETED:
                await release_satellites(session, mission.id, planned_satellite_ids(mission.plan))
            await session.commit()

    async def _fail(self, mission_id: int, exc: Exception) -> None:
        """Mark the mission failed and record why; a mission that already ended is left as is."""
        # A planned failure carries a message for the operator; anything else shows its type.
        message = (
            str(exc) if isinstance(exc, MissionFailedError) else f"{type(exc).__name__}: {exc}"
        )
        try:
            async with self._sessions() as session:
                mission = await self._lock(session, mission_id)
                if is_terminal(mission.status):
                    logger.warning(
                        "mission %s already %s; error: %s",
                        mission_id,
                        mission.status.value,
                        message,
                    )
                    return
                was_executing = mission.status is MissionStatus.EXECUTING
                mission.status = transition(mission.status, MissionStatus.FAILED)
                mission.error = message
                if was_executing:
                    await release_satellites(
                        session, mission.id, planned_satellite_ids(mission.plan)
                    )
                await session.commit()
        except Exception:  # noqa: BLE001 - nothing more can be done if the database is gone
            logger.exception("mission %s: could not record the failure", mission_id)
