"""Tests that the app starts even when its database is down, as the README promises."""

import asyncio

from app.core.config import Settings
from app.main import create_app

# Nothing listens on port 1, so every connection is refused at once.
UNREACHABLE = "postgresql+asyncpg://endurance:pw@127.0.0.1:1/endurance"
# Seconds startup may take; preparing the checkpointer alone waits longer than this when the
# database is down, so a pass proves that startup does not wait for it.
STARTUP_LIMIT_S = 3.0


async def test_the_app_starts_and_stops_without_a_database() -> None:
    app = create_app(Settings(_env_file=None, database_url=UNREACHABLE))

    async with app.router.lifespan_context(app):
        assert app.state.mission_runner is not None


async def test_startup_does_not_wait_for_the_checkpointer_to_connect() -> None:
    app = create_app(Settings(_env_file=None, database_url=UNREACHABLE))

    async with asyncio.timeout(STARTUP_LIMIT_S):
        async with app.router.lifespan_context(app):
            assert not app.state.recovery_task.done()
