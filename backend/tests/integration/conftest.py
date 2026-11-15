"""Fixtures for integration tests: a freshly created and migrated Postgres database per test.

The database is named by TEST_DATABASE_URL and must end in `_test`, because it is
dropped and recreated. Without a reachable Postgres the tests skip locally and fail in CI.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_TEST_DATABASE_URL = "postgresql+asyncpg://endurance:change-me@localhost:5432/endurance_test"


async def _recreate_database(url: URL) -> None:
    """Drop and create the test database through the `postgres` maintenance database."""
    admin = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
            await connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        await admin.dispose()


def alembic_config(database_url: str) -> Config:
    """Return the project's Alembic config pointed at `database_url`."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    # ConfigParser treats % as interpolation, so a literal one is doubled.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture
def fresh_database_url() -> str:
    """URL of an empty database with no tables."""
    url = make_url(os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL))
    if not (url.database or "").endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL must name a database ending in '_test'")
    try:
        asyncio.run(_recreate_database(url))
    except OSError as exc:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"Postgres is not reachable: {exc}")
    return url.render_as_string(hide_password=False)


@pytest.fixture
def database_url(fresh_database_url: str) -> str:
    """URL of a database migrated to the latest revision."""
    command.upgrade(alembic_config(fresh_database_url), "head")
    return fresh_database_url


@pytest.fixture
async def session(database_url: str) -> AsyncIterator[AsyncSession]:
    """A session on the migrated test database."""
    engine = create_async_engine(database_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()
