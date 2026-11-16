"""Tests that the app starts even when its database is down, as the README promises."""

from app.core.config import Settings
from app.main import create_app

# Nothing listens on port 1, so every connection is refused at once.
UNREACHABLE = "postgresql+asyncpg://endurance:pw@127.0.0.1:1/endurance"


async def test_the_app_starts_and_stops_without_a_database() -> None:
    app = create_app(Settings(_env_file=None, database_url=UNREACHABLE))

    async with app.router.lifespan_context(app):
        assert app.state.mission_runner is not None
