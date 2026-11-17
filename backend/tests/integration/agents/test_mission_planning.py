"""Integration tests: a mission planned by the real nodes, with a fake model and fake tools.

The runner, the graph, the checkpointer and Postgres are real; only the language model and the
MCP tools are replaced, so nothing here needs Ollama or a network.
"""

from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agents.nodes import build_nodes
from app.agents.safety import validate_plan
from app.models import Mission
from app.orchestration.checkpointer import MissionCheckpointer
from app.schemas.mission import MissionPlan, MissionSpec, MissionStatus, SensorType
from app.services.mission_runner import MissionRunner
from tests.factories import FakeProvider, FakeTools
from tests.unit.agents.helpers import T0, hotspot, make_pass, sat

BBOX = [-123.5, 38.5, -120.5, 41.5]
CAPABILITIES = '{"required_capabilities": ["thermal", "optical"]}'
PICKS = (
    '{"picks": [{"pass_number": 1, "reason": "Thermal first."},'
    ' {"pass_number": 2, "reason": "Then optical."}], "summary": "Two looks."}'
)

SessionFactory = async_sessionmaker[AsyncSession]


@pytest.fixture
async def session_factory(database_url: str) -> AsyncIterator[SessionFactory]:
    """Sessions on the migrated test database."""
    engine = create_async_engine(database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def tools(passes: bool = True) -> FakeTools:
    return FakeTools(
        satellites=[sat(1, SensorType.THERMAL), sat(2, SensorType.OPTICAL)],
        passes=[make_pass(1, 1, T0 + 10, "thermal"), make_pass(2, 1, T0 + 30, "optical")]
        if passes
        else [],
        hotspots=[hotspot(1, 390.0)],
        sim_time_min=T0,
    )


async def plan_a_mission(
    database_url: str, session_factory: SessionFactory, provider: FakeProvider, fake: FakeTools
) -> Mission:
    """Add a draft mission, run it until the graph stops, and return the row."""
    async with session_factory() as session:
        mission = Mission(objective="Watch the fire near Redding.", region_bbox=BBOX)
        session.add(mission)
        await session.commit()
        mission_id = mission.id
    runner = MissionRunner(
        session_factory, MissionCheckpointer(database_url), build_nodes(provider, fake.source)
    )
    try:
        await runner.start(mission_id)
        await runner.wait()
    finally:
        await runner.close()
    async with session_factory() as session:
        result = await session.execute(select(Mission).where(Mission.id == mission_id))
        return result.scalar_one()


async def test_a_mission_goes_from_objective_to_a_safe_plan_at_awaiting_approval(
    database_url: str, session_factory: SessionFactory
) -> None:
    provider = FakeProvider(CAPABILITIES, PICKS)
    fake = tools()

    mission = await plan_a_mission(database_url, session_factory, provider, fake)

    assert mission.status is MissionStatus.AWAITING_APPROVAL
    assert mission.error is None
    spec = MissionSpec.model_validate(mission.spec)
    plan = MissionPlan.model_validate(mission.plan)
    assert spec.region_bbox == tuple(BBOX)
    assert plan.planner == "llm"
    assert mission.safety == {"passed": True, "issues": []}
    # The stored plan passes the safety check when it is run again from the same facts.
    satellites = [sat(1, SensorType.THERMAL), sat(2, SensorType.OPTICAL)]
    passes = [make_pass(1, 1, T0 + 10, "thermal"), make_pass(2, 1, T0 + 30, "optical")]
    assert validate_plan(spec, plan, satellites, passes).passed
    assert fake.called == ["get_hotspots", "list_satellites", "find_passes"]


async def test_two_bad_planner_replies_store_the_greedy_plan_labelled_as_such(
    database_url: str, session_factory: SessionFactory
) -> None:
    provider = FakeProvider(CAPABILITIES, "not json", "not json either")

    mission = await plan_a_mission(database_url, session_factory, provider, tools())

    assert mission.status is MissionStatus.AWAITING_APPROVAL
    assert MissionPlan.model_validate(mission.plan).planner == "greedy_fallback"
    assert mission.safety == {"passed": True, "issues": []}


async def test_a_region_without_a_pass_fails_the_mission_with_a_message_that_says_so(
    database_url: str, session_factory: SessionFactory
) -> None:
    provider = FakeProvider('{"required_capabilities": ["thermal"]}')

    mission = await plan_a_mission(database_url, session_factory, provider, tools(passes=False))

    assert mission.status is MissionStatus.FAILED
    assert mission.error is not None
    assert "nothing to plan" in mission.error
    assert mission.plan is None


async def test_an_unreachable_model_fails_the_mission_with_a_message_that_says_so(
    database_url: str, session_factory: SessionFactory
) -> None:
    provider = FakeProvider(httpx.ConnectError("refused"))

    mission = await plan_a_mission(database_url, session_factory, provider, tools())

    assert mission.status is MissionStatus.FAILED
    assert mission.error is not None
    assert "language model could not be reached" in mission.error
    assert mission.spec is None
