"""Health checks for the database and the host's Ollama server."""

import asyncio
import logging

import httpx
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.schemas.health import DependencyStatus, HealthResponse

logger = logging.getLogger(__name__)


async def check_database(engine: AsyncEngine, timeout_s: float) -> DependencyStatus:
    """Return "ok" if a trivial query succeeds within `timeout_s` seconds."""

    async def _ping() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_ping(), timeout=timeout_s)
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        logger.warning("database health check failed", extra={"reason": str(exc)})
        return "down"
    return "ok"


async def check_ollama(
    client: httpx.AsyncClient, base_url: str, timeout_s: float
) -> DependencyStatus:
    """Return "ok" if Ollama answers its model list within `timeout_s` seconds."""
    try:
        response = await client.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout_s)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("ollama health check failed", extra={"reason": str(exc)})
        return "down"
    return "ok"


async def get_health(
    engine: AsyncEngine, client: httpx.AsyncClient, ollama_base_url: str, timeout_s: float
) -> HealthResponse:
    """Check both dependencies at once and report each one's status."""
    db, ollama = await asyncio.gather(
        check_database(engine, timeout_s),
        check_ollama(client, ollama_base_url, timeout_s),
    )
    return HealthResponse(db=db, ollama=ollama)
