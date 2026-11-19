"""Fixtures for API integration tests: the app on a migrated, seeded test database."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agents.nodes import build_nodes
from app.core.config import Settings
from app.core.db import get_session
from app.core.hotspots import get_hotspot_service
from app.core.missions import get_mission_runner, get_session_factory
from app.core.sim_clock import get_sim_clock
from app.main import create_app
from app.orchestration.checkpointer import MissionCheckpointer
from app.orchestration.graph import GraphNodes
from app.schemas.mission import SensorType
from app.services.audit import AuditLog
from app.services.hotspots import HotspotService
from app.services.mission_events import MissionEvents
from app.services.mission_runner import MissionRunner
from scripts.seed import load_profiles, seed_satellites
from tests.factories import FakeProvider, FakeTools, stepping_sim_clock
from tests.unit.agents.helpers import T0, hotspot, make_pass, sat

# Real seconds the fake clock advances between two reads; 1 second is 1 sim minute.
CLOCK_STEP_S = 3.0


def _refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("tests never use the network", request=request)


@pytest.fixture
def firms_key() -> str:
    """The FIRMS key the app is configured with; empty means synthetic hotspots only."""
    return ""


@pytest.fixture
def firms_transport() -> httpx.MockTransport:
    """The transport the hotspot service uses for FIRMS; the default refuses every request."""
    return httpx.MockTransport(_refuse)


CAPABILITIES = '{"required_capabilities": ["thermal", "optical"]}'
PICKS = (
    '{"picks": [{"pass_number": 1, "reason": "Thermal first."},'
    ' {"pass_number": 2, "reason": "Then optical."}], "summary": "Two looks."}'
)


@pytest.fixture
def mission_tools() -> FakeTools:
    """The MCP tools the agents use: a thermal and an optical satellite over one fire."""
    return FakeTools(
        satellites=[sat(1, SensorType.THERMAL), sat(2, SensorType.OPTICAL)],
        passes=[make_pass(1, 1, T0 + 10, "thermal"), make_pass(2, 1, T0 + 30, "optical")],
        hotspots=[hotspot(1, 390.0)],
        sim_time_min=T0,
    )


@pytest.fixture
def graph_nodes(mission_tools: FakeTools) -> GraphNodes:
    """The mission graph's nodes: the real agents with a fake model and the fake tools."""
    return build_nodes(FakeProvider(CAPABILITIES, PICKS), mission_tools.source)


@pytest.fixture
async def session_factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions on the test database, for the runner and for streams, as the app has them."""
    engine = create_async_engine(database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def audit_log(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AuditLog]:
    """The audit log the runner, the event channel and the routes share, as the app builds it."""
    audit = AuditLog(session_factory)
    yield audit
    await audit.close()


@pytest.fixture
def mission_events(audit_log: AuditLog) -> MissionEvents:
    """The event channel the runner and the routes share, as the app builds it."""
    return MissionEvents(audit_log)


@pytest.fixture
async def mission_runner(
    database_url: str,
    graph_nodes: GraphNodes,
    mission_events: MissionEvents,
    session_factory: async_sessionmaker[AsyncSession],
    audit_log: AuditLog,
) -> AsyncIterator[MissionRunner]:
    """A runner on the test database; closed at the end so no run outlives its test."""
    runner = MissionRunner(
        session_factory, MissionCheckpointer(database_url), graph_nodes, mission_events, audit_log
    )
    # Before any test session opens a transaction: see `MissionRunner.prepare`.
    await runner.prepare()
    yield runner
    await runner.close()


@pytest.fixture
async def app(
    database_url: str,
    session: AsyncSession,
    firms_key: str,
    firms_transport: httpx.MockTransport,
    mission_runner: MissionRunner,
    mission_events: MissionEvents,
    session_factory: async_sessionmaker[AsyncSession],
    audit_log: AuditLog,
) -> FastAPI:
    """The app on the test database: seeded satellites and synthetic hotspots, a stepping clock."""
    settings = Settings(_env_file=None, database_url=database_url)
    await seed_satellites(session, load_profiles(settings.data_dir))
    app = create_app(settings)
    app.state.mission_events = mission_events
    app.state.audit_log = audit_log
    clock = stepping_sim_clock(CLOCK_STEP_S)

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_sim_clock] = lambda: clock
    app.dependency_overrides[get_mission_runner] = lambda: mission_runner
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    # By default no FIRMS key and a transport that refuses every request: synthetic only.
    hotspots = HotspotService(
        httpx.AsyncClient(transport=firms_transport), firms_key, settings.data_dir
    )
    await hotspots.seed_if_empty(session)
    app.dependency_overrides[get_hotspot_service] = lambda: hotspots
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client for `app`."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://backend.test") as client:
        yield client
