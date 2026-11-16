"""Router for GET /health."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings, get_settings
from app.core.db import get_engine
from app.core.http import get_http_client
from app.schemas.health import HealthResponse
from app.services.health import get_health

router = APIRouter(tags=["health"])


@router.get("/health")
async def read_health(
    engine: Annotated[AsyncEngine, Depends(get_engine)],
    client: Annotated[httpx.AsyncClient, Depends(get_http_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Report database, Ollama and MCP status; always 200 so the app stays usable."""
    return await get_health(
        engine,
        client,
        settings.ollama_base_url,
        settings.mcp_satellite_ops_url,
        settings.health_timeout_s,
    )
