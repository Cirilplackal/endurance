"""Fixtures for API integration tests: the app on a migrated, seeded test database."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import get_session
from app.core.hotspots import get_hotspot_service
from app.core.sim_clock import get_sim_clock
from app.main import create_app
from app.services.hotspots import HotspotService
from scripts.seed import load_profiles, seed_satellites
from tests.factories import stepping_sim_clock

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


@pytest.fixture
async def app(
    database_url: str,
    session: AsyncSession,
    firms_key: str,
    firms_transport: httpx.MockTransport,
) -> FastAPI:
    """The app on the test database: seeded satellites and synthetic hotspots, a stepping clock."""
    settings = Settings(_env_file=None, database_url=database_url)
    await seed_satellites(session, load_profiles(settings.data_dir))
    app = create_app(settings)
    clock = stepping_sim_clock(CLOCK_STEP_S)

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_sim_clock] = lambda: clock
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
