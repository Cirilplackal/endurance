"""Tests for the checkpointer's pure helpers: the connection URL and the thread config."""

import pytest

from app.orchestration.checkpointer import checkpoint_url, thread_config


class TestCheckpointUrl:
    def test_the_asyncpg_driver_becomes_the_plain_postgres_one(self) -> None:
        url = checkpoint_url("postgresql+asyncpg://endurance:secret@db:5432/endurance")

        assert url == "postgresql://endurance:secret@db:5432/endurance"

    def test_the_password_is_kept_not_masked(self) -> None:
        assert ":secret@" in checkpoint_url("postgresql+asyncpg://u:secret@h/d")

    def test_a_url_that_is_already_plain_is_unchanged(self) -> None:
        assert checkpoint_url("postgresql://u:p@h:5433/d") == "postgresql://u:p@h:5433/d"

    def test_special_characters_in_the_password_stay_encoded(self) -> None:
        url = checkpoint_url("postgresql+asyncpg://u:p%40ss%2F@h/d")

        assert url == "postgresql://u:p%40ss%2F@h/d"


@pytest.mark.parametrize("mission_id", [1, 42])
def test_the_thread_id_is_the_mission_id(mission_id: int) -> None:
    assert thread_config(mission_id) == {"configurable": {"thread_id": str(mission_id)}}
