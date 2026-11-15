"""Fixtures for API integration tests: the app on a migrated, seeded test database."""

from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import get_session
from app.core.sim_clock import get_sim_clock
from app.main import create_app
from scripts.seed import load_profiles, seed_satellites
from tests.factories import stepping_sim_clock

# Real seconds the fake clock advances between two reads; 1 second is 1 sim minute.
CLOCK_STEP_S = 3.0


@pytest.fixture
async def client(database_url: str, session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client for the app, with the four satellites seeded and a stepping sim clock."""
    settings = Settings(_env_file=None, database_url=database_url)
    await seed_satellites(session, load_profiles(settings.data_dir))
    app = create_app(settings)
    clock = stepping_sim_clock(CLOCK_STEP_S)

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_sim_clock] = lambda: clock
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://backend.test") as client:
        yield client
