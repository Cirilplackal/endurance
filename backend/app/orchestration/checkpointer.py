"""The Postgres checkpointer: saves the graph's state after every step, in the app's database.

The thread ID of a run is its mission ID, so one mission has one history. LangGraph creates and
migrates its own tables (`checkpoints`, `checkpoint_writes`, ...) on first use.
"""

import asyncio

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import make_url

# Connections the checkpointer may hold open at once.
POOL_MAX_SIZE = 4
# Seconds to wait for the first connection before giving up.
CONNECT_TIMEOUT_S = 10.0


def checkpoint_url(database_url: str) -> str:
    """Turn the app's SQLAlchemy URL (asyncpg) into the plain one psycopg expects."""
    return make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)


def thread_config(mission_id: int) -> RunnableConfig:
    """The LangGraph config that selects a mission's run: the thread ID is the mission ID."""
    return {"configurable": {"thread_id": str(mission_id)}}


class MissionCheckpointer:
    """Opens the connection pool and the checkpoint tables on first use, so startup needs no DB."""

    def __init__(self, database_url: str) -> None:
        self._url = checkpoint_url(database_url)
        self._pool: AsyncConnectionPool | None = None
        self._saver: AsyncPostgresSaver | None = None
        self._lock = asyncio.Lock()

    async def get(self) -> AsyncPostgresSaver:
        """Return the saver, connecting and creating its tables the first time."""
        async with self._lock:
            if self._saver is None:
                self._saver = await self._open()
            return self._saver

    async def _open(self) -> AsyncPostgresSaver:
        """Open the pool and set up the tables; leave nothing open if either fails."""
        pool = AsyncConnectionPool(
            self._url,
            max_size=POOL_MAX_SIZE,
            # The saver's own requirements: autocommit, no prepared statements, dict rows.
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            open=False,
        )
        try:
            await pool.open(wait=True, timeout=CONNECT_TIMEOUT_S)
            saver = AsyncPostgresSaver(pool)  # type: ignore[arg-type]
            await saver.setup()
        except BaseException:
            await pool.close()
            raise
        self._pool = pool
        return saver

    async def close(self) -> None:
        """Close the pool if it was ever opened."""
        async with self._lock:
            if self._pool is not None:
                await self._pool.close()
            self._pool = None
            self._saver = None
