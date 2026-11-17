"""Integration tests for the mission runner: real Postgres, stub nodes, no LLM.

A "restart" here is a new runner with a new checkpointer on the same database, which is all a
rebuilt app has in common with the old one.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.errors import NotFoundError
from app.models import Mission
from app.orchestration.checkpointer import MissionCheckpointer
from app.orchestration.errors import MissionFailedError
from app.orchestration.graph import GraphNodes, Node
from app.orchestration.state import MissionState
from app.schemas.mission import MissionStatus
from app.services.mission_runner import MissionRunner
from app.services.mission_states import InvalidTransitionError
from tests.factories import recording_nodes

BBOX = [-123.5, 38.5, -120.5, 41.5]
STATUS = MissionStatus
THREE_STEPS = ["commander_parse", "planner_allocate", "safety_validate"]

SessionFactory = async_sessionmaker[AsyncSession]
MakeRunner = Callable[..., MissionRunner]


@pytest.fixture
async def session_factory(database_url: str) -> AsyncIterator[SessionFactory]:
    """Sessions on the migrated test database."""
    engine = create_async_engine(database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def make_runner(
    database_url: str, session_factory: SessionFactory
) -> AsyncIterator[MakeRunner]:
    """Build runners as an app would: each gets its own checkpointer. All are closed at the end."""
    runners: list[MissionRunner] = []

    def make(nodes: GraphNodes | None = None) -> MissionRunner:
        runner = MissionRunner(session_factory, MissionCheckpointer(database_url), nodes)
        runners.append(runner)
        return runner

    yield make
    for runner in runners:
        await runner.close()


async def add_mission(
    session_factory: SessionFactory, status: MissionStatus = STATUS.DRAFT, **columns: Any
) -> int:
    """Insert a mission row and return its ID."""
    async with session_factory() as session:
        mission = Mission(
            objective="Watch the fire near Redding.",
            region_bbox=BBOX,
            priority="high",
            status=status,
            **columns,
        )
        session.add(mission)
        await session.commit()
        return mission.id


async def load(session_factory: SessionFactory, mission_id: int) -> Mission:
    """Read a mission fresh from the database."""
    async with session_factory() as session:
        result = await session.execute(select(Mission).where(Mission.id == mission_id))
        return result.scalar_one()


async def force_status(
    session_factory: SessionFactory, mission_id: int, status: MissionStatus, **columns: Any
) -> None:
    """Put a row in a state a crash could have left, bypassing the lifecycle."""
    async with session_factory() as session:
        statement = update(Mission).where(Mission.id == mission_id).values(status=status, **columns)
        await session.execute(statement)
        await session.commit()


async def run_to_the_pause(
    runner: MissionRunner, session_factory: SessionFactory, mission_id: int
) -> None:
    """Start a mission and wait until the graph stops."""
    await runner.start(mission_id)
    await runner.wait()


def blocking(reached: asyncio.Event) -> Node:
    """A node that signals it has started, then never finishes: a crash in the middle of a step."""

    async def node(state: MissionState) -> dict[str, Any]:
        reached.set()
        await asyncio.Event().wait()
        return {}

    return node


def failing(error: Exception) -> Node:
    """A node that raises `error`."""

    async def node(state: MissionState) -> dict[str, Any]:
        raise error

    return node


class TestPrepare:
    async def test_it_creates_the_checkpoint_tables_before_any_mission_exists(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        await make_runner().prepare()

        async with session_factory() as session:
            result = await session.execute(text("SELECT to_regclass('public.checkpoints')"))
        assert result.scalar_one() == "checkpoints"

    async def test_it_waits_for_an_open_transaction_not_the_mission(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        # The tables are made with CREATE INDEX CONCURRENTLY, which waits for open transactions.
        async with session_factory() as other:
            await other.execute(text("SELECT 1"))
            preparing = asyncio.create_task(make_runner().prepare())
            await asyncio.sleep(0.5)
            assert not preparing.done()
        await asyncio.wait_for(preparing, timeout=10)


class TestStart:
    async def test_a_started_mission_reaches_awaiting_approval_and_stops(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        calls: list[str] = []
        runner = make_runner(recording_nodes(calls))
        mission_id = await add_mission(session_factory)

        await run_to_the_pause(runner, session_factory, mission_id)

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.AWAITING_APPROVAL
        assert calls == THREE_STEPS
        assert mission.spec is not None
        assert mission.plan is not None
        assert mission.safety == {"passed": True, "issues": []}
        assert mission.report is None

    async def test_start_returns_with_the_mission_in_planning(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        reached = asyncio.Event()
        runner = make_runner(recording_nodes([], planner_allocate=blocking(reached)))
        mission_id = await add_mission(session_factory)

        await runner.start(mission_id)
        await reached.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.PLANNING

    async def test_each_step_is_written_to_the_row_as_it_finishes(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        seen: list[tuple[str, MissionStatus, bool, bool, bool]] = []

        def watch(name: str) -> Node:
            async def node(state: MissionState) -> dict[str, Any]:
                row = await load(session_factory, state["mission_id"])
                seen.append(
                    (
                        name,
                        row.status,
                        row.spec is not None,
                        row.plan is not None,
                        row.safety is not None,
                    )
                )
                return {}

            return node

        runner = make_runner(
            GraphNodes(
                planner_allocate=_after(watch("planner"), _plan_stub),
                safety_validate=_after(watch("safety"), _safety_stub),
            )
        )
        mission_id = await add_mission(session_factory)

        await run_to_the_pause(runner, session_factory, mission_id)

        # Before the planner runs the spec is stored; before the safety check the plan is.
        assert seen == [
            ("planner", STATUS.PLANNING, True, False, False),
            ("safety", STATUS.PLANNING, True, True, False),
        ]

    async def test_the_graph_starts_from_the_operators_input(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        runner = make_runner()
        mission_id = await add_mission(session_factory)

        await run_to_the_pause(runner, session_factory, mission_id)

        spec = (await load(session_factory, mission_id)).spec
        assert spec is not None
        assert spec["objective"] == "Watch the fire near Redding."
        assert spec["region_bbox"] == BBOX
        assert spec["priority"] == "high"

    async def test_a_mission_that_does_not_exist_is_not_found(
        self, make_runner: MakeRunner
    ) -> None:
        with pytest.raises(NotFoundError):
            await make_runner().start(999)

    async def test_a_mission_cannot_be_started_twice(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        runner = make_runner()
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)

        with pytest.raises(InvalidTransitionError):
            await runner.start(mission_id)


class TestApprove:
    async def test_approve_runs_the_mission_to_completed(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        calls: list[str] = []
        runner = make_runner(recording_nodes(calls))
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)

        await runner.resume(mission_id, "approve", "Looks good.")
        await runner.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.COMPLETED
        assert mission.decision_note == "Looks good."
        assert mission.report is not None
        assert mission.error is None
        assert calls[3:] == ["execute", "commander_report"]

    async def test_after_a_restart_approve_continues_the_same_mission_to_its_end(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        first_calls: list[str] = []
        first = make_runner(recording_nodes(first_calls))
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(first, session_factory, mission_id)
        await first.close()

        second_calls: list[str] = []
        second = make_runner(recording_nodes(second_calls))
        await second.resume(mission_id, "approve", None)
        await second.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.COMPLETED
        assert mission.report is not None
        # The second app ran only what was left; the first three steps were not repeated.
        assert second_calls == ["execute", "commander_report"]

    async def test_approve_moves_the_mission_to_executing_before_it_returns(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        reached = asyncio.Event()
        runner = make_runner(recording_nodes([], execute=blocking(reached)))
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)

        await runner.resume(mission_id, "approve", None)
        await reached.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.EXECUTING


class TestReject:
    async def test_reject_ends_the_mission_as_rejected_and_runs_no_execute_step(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        calls: list[str] = []
        runner = make_runner(recording_nodes(calls))
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)

        await runner.resume(mission_id, "reject", "Wrong region.")
        await runner.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.REJECTED
        assert mission.decision_note == "Wrong region."
        assert mission.report is None
        assert calls == THREE_STEPS

    async def test_after_a_restart_reject_still_ends_the_mission_as_rejected(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        first = make_runner()
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(first, session_factory, mission_id)
        await first.close()

        calls: list[str] = []
        second = make_runner(recording_nodes(calls))
        await second.resume(mission_id, "reject", None)
        await second.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.REJECTED
        assert calls == []


class TestDecisionRules:
    @pytest.mark.parametrize("decision", ["approve", "reject"])
    async def test_a_mission_that_is_not_awaiting_approval_cannot_be_decided(
        self, make_runner: MakeRunner, session_factory: SessionFactory, decision: Any
    ) -> None:
        mission_id = await add_mission(session_factory)

        with pytest.raises(InvalidTransitionError):
            await make_runner().resume(mission_id, decision, None)

    async def test_a_second_decision_is_refused(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        runner = make_runner()
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)
        await runner.resume(mission_id, "approve", None)

        with pytest.raises(InvalidTransitionError):
            await runner.resume(mission_id, "reject", None)
        await runner.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.COMPLETED

    async def test_a_decision_for_a_mission_that_does_not_exist_is_not_found(
        self, make_runner: MakeRunner
    ) -> None:
        with pytest.raises(NotFoundError):
            await make_runner().resume(999, "approve", None)


class TestFailure:
    async def test_an_exception_in_a_node_fails_the_mission_and_records_the_error(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        nodes = recording_nodes([], planner_allocate=failing(RuntimeError("planner exploded")))
        runner = make_runner(nodes)
        mission_id = await add_mission(session_factory)

        await run_to_the_pause(runner, session_factory, mission_id)

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.FAILED
        assert mission.error == "RuntimeError: planner exploded"
        assert mission.plan is None

    async def test_an_exception_after_approval_fails_the_mission_too(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        nodes = recording_nodes([], execute=failing(ValueError("no capture")))
        runner = make_runner(nodes)
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)

        await runner.resume(mission_id, "approve", None)
        await runner.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.FAILED
        assert mission.error == "ValueError: no capture"

    async def test_a_planned_failure_is_recorded_as_its_message_without_a_type_name(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        nodes = recording_nodes(
            [], planner_allocate=failing(MissionFailedError("No pass exists in this region."))
        )
        mission_id = await add_mission(session_factory)

        await run_to_the_pause(make_runner(nodes), session_factory, mission_id)

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.FAILED
        assert mission.error == "No pass exists in this region."

    async def test_a_node_that_returns_an_error_fails_the_mission_and_stops_the_run(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        async def commander(state: MissionState) -> dict[str, Any]:
            return {"error": "The objective could not be parsed."}

        calls: list[str] = []
        runner = make_runner(recording_nodes(calls, commander_parse=commander))
        mission_id = await add_mission(session_factory)

        await run_to_the_pause(runner, session_factory, mission_id)

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.FAILED
        assert mission.error == "MissionNodeError: The objective could not be parsed."
        assert calls == ["commander_parse"]

    async def test_a_failed_mission_is_not_picked_up_on_the_next_startup(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        nodes = recording_nodes([], safety_validate=failing(RuntimeError("boom")))
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(make_runner(nodes), session_factory, mission_id)

        assert await make_runner().recover() == []


class TestFailureRecording:
    async def test_a_mission_that_already_ended_keeps_its_status_when_a_failure_arrives(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        mission_id = await add_mission(session_factory, STATUS.COMPLETED)

        await make_runner()._fail(mission_id, RuntimeError("too late"))

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.COMPLETED
        assert mission.error is None

    async def test_a_database_that_is_gone_does_not_raise_from_the_failure_handler(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        unreachable = create_async_engine("postgresql+asyncpg://u:p@127.0.0.1:1/none")
        runner = MissionRunner(
            async_sessionmaker(unreachable),
            MissionCheckpointer("postgresql://u:p@127.0.0.1:1/none"),
        )

        await runner._fail(1, RuntimeError("nobody can hear this"))

        await unreachable.dispose()


class TestRecover:
    async def test_a_mission_left_in_planning_is_continued_from_its_checkpoint(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        reached = asyncio.Event()
        crashed = make_runner(recording_nodes([], planner_allocate=blocking(reached)))
        mission_id = await add_mission(session_factory)
        await crashed.start(mission_id)
        await reached.wait()
        await crashed.close()
        assert (await load(session_factory, mission_id)).status is STATUS.PLANNING

        calls: list[str] = []
        restarted = make_runner(recording_nodes(calls))
        recovered = await restarted.recover()
        await restarted.wait()

        assert recovered == [mission_id]
        assert (await load(session_factory, mission_id)).status is STATUS.AWAITING_APPROVAL
        # The commander had finished before the crash, so it is not run again.
        assert calls == ["planner_allocate", "safety_validate"]

    async def test_a_planning_mission_with_no_checkpoint_starts_again(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        mission_id = await add_mission(session_factory, STATUS.PLANNING)
        calls: list[str] = []
        runner = make_runner(recording_nodes(calls))

        await runner.recover()
        await runner.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.AWAITING_APPROVAL
        assert calls == THREE_STEPS

    async def test_an_executing_mission_is_continued_to_its_end(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        reached = asyncio.Event()
        crashed = make_runner(recording_nodes([], execute=blocking(reached)))
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(crashed, session_factory, mission_id)
        await crashed.resume(mission_id, "approve", "Go.")
        await reached.wait()
        await crashed.close()

        calls: list[str] = []
        restarted = make_runner(recording_nodes(calls))
        await restarted.recover()
        await restarted.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.COMPLETED
        assert calls == ["execute", "commander_report"]

    async def test_an_approval_saved_on_the_row_but_never_given_to_the_graph_is_resent(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(make_runner(), session_factory, mission_id)
        # The crash came after the row said executing but before the graph heard the decision.
        await force_status(session_factory, mission_id, STATUS.EXECUTING, decision_note="Go.")

        calls: list[str] = []
        restarted = make_runner(recording_nodes(calls))
        await restarted.recover()
        await restarted.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.COMPLETED
        assert calls == ["execute", "commander_report"]

    async def test_a_pause_that_was_never_recorded_is_recorded(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(make_runner(), session_factory, mission_id)
        # The crash came after the graph paused but before the row said so.
        await force_status(session_factory, mission_id, STATUS.PLANNING)

        restarted = make_runner()
        await restarted.recover()
        await restarted.wait()

        assert (await load(session_factory, mission_id)).status is STATUS.AWAITING_APPROVAL

    async def test_a_finished_run_the_row_never_heard_about_is_completed(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        runner = make_runner()
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)
        await runner.resume(mission_id, "approve", None)
        await runner.wait()
        # The crash came after the last node but before the row was updated.
        await force_status(session_factory, mission_id, STATUS.EXECUTING, report=None)

        restarted = make_runner()
        await restarted.recover()
        await restarted.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.COMPLETED
        assert mission.report is not None

    async def test_a_row_that_disagrees_with_its_checkpoint_fails_with_a_reason(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        runner = make_runner()
        mission_id = await add_mission(session_factory)
        await run_to_the_pause(runner, session_factory, mission_id)
        await runner.resume(mission_id, "reject", None)
        await runner.wait()
        await force_status(session_factory, mission_id, STATUS.PLANNING)

        restarted = make_runner()
        await restarted.recover()
        await restarted.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.FAILED
        assert mission.error is not None
        assert "run is over" in mission.error

    async def test_an_executing_mission_with_no_checkpoint_fails_with_a_reason(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        mission_id = await add_mission(session_factory, STATUS.EXECUTING)

        runner = make_runner()
        await runner.recover()
        await runner.wait()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.FAILED
        assert mission.error is not None
        assert "No checkpoint" in mission.error

    async def test_only_missions_in_planning_or_executing_are_picked_up(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        planning = await add_mission(session_factory, STATUS.PLANNING)
        executing_done = [
            await add_mission(session_factory, status)
            for status in (STATUS.DRAFT, STATUS.COMPLETED, STATUS.REJECTED, STATUS.FAILED)
        ]
        paused = await add_mission(session_factory, STATUS.AWAITING_APPROVAL)
        runner = make_runner()

        recovered = await runner.recover()
        await runner.wait()

        assert recovered == [planning]
        for mission_id, status in zip(
            executing_done,
            (STATUS.DRAFT, STATUS.COMPLETED, STATUS.REJECTED, STATUS.FAILED),
            strict=True,
        ):
            assert (await load(session_factory, mission_id)).status is status
        assert (await load(session_factory, paused)).status is STATUS.AWAITING_APPROVAL

    async def test_with_nothing_to_recover_it_returns_an_empty_list(
        self, make_runner: MakeRunner
    ) -> None:
        assert await make_runner().recover() == []


class TestClose:
    async def test_closing_cancels_a_run_in_flight_and_leaves_the_row_for_recovery(
        self, make_runner: MakeRunner, session_factory: SessionFactory
    ) -> None:
        reached = asyncio.Event()
        runner = make_runner(recording_nodes([], safety_validate=blocking(reached)))
        mission_id = await add_mission(session_factory)
        await runner.start(mission_id)
        await reached.wait()

        await runner.close()

        mission = await load(session_factory, mission_id)
        assert mission.status is STATUS.PLANNING
        assert mission.error is None


async def _plan_stub(state: MissionState) -> dict[str, Any]:
    return {"plan": {"assignments": [], "summary": "A plan.", "planner": "greedy_fallback"}}


async def _safety_stub(state: MissionState) -> dict[str, Any]:
    return {"safety": {"passed": True, "issues": []}}


def _after(
    first: Node,
    then: Node,
) -> Node:
    """A node that runs `first` for its side effect and returns what `then` returns."""

    async def node(state: MissionState) -> dict[str, Any]:
        await first(state)
        return await then(state)

    return node
