"""Integration tests for the Postgres checkpointer: its tables, and one saver per connection."""

import psycopg
import pytest

from app.orchestration.checkpointer import MissionCheckpointer, checkpoint_url


async def _tables(database_url: str) -> set[str]:
    async with await psycopg.AsyncConnection.connect(checkpoint_url(database_url)) as connection:
        cursor = await connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
        return {row[0] for row in await cursor.fetchall()}


async def test_the_first_use_creates_the_checkpoint_tables_in_the_app_database(
    database_url: str,
) -> None:
    checkpointer = MissionCheckpointer(database_url)
    try:
        await checkpointer.get()

        assert {"checkpoints", "checkpoint_writes", "checkpoint_blobs"} <= await _tables(
            database_url
        )
    finally:
        await checkpointer.close()


async def test_it_returns_the_same_saver_every_time(database_url: str) -> None:
    checkpointer = MissionCheckpointer(database_url)
    try:
        assert await checkpointer.get() is await checkpointer.get()
    finally:
        await checkpointer.close()


async def test_it_can_be_closed_and_opened_again(database_url: str) -> None:
    checkpointer = MissionCheckpointer(database_url)
    first = await checkpointer.get()
    await checkpointer.close()

    second = await checkpointer.get()
    await checkpointer.close()

    assert first is not second


async def test_closing_one_that_was_never_opened_does_nothing(database_url: str) -> None:
    await MissionCheckpointer(database_url).close()


async def test_an_unreachable_database_raises_and_leaves_nothing_open(
    fresh_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.orchestration.checkpointer.CONNECT_TIMEOUT_S", 0.5)
    unreachable = fresh_database_url.replace(":5433/", ":1/").replace(":5432/", ":1/")
    checkpointer = MissionCheckpointer(unreachable)

    with pytest.raises(Exception):  # noqa: B017, PT011 - psycopg raises its own timeout error
        await checkpointer.get()

    assert checkpointer._saver is None
    assert checkpointer._pool is None
