"""App factory: settings, logging, error handlers, shared clients and routers."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agents.nodes import build_nodes
from app.api import fleet, health, hotspots, internal, missions, sim
from app.core.config import Settings, get_settings
from app.core.db import create_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.llm.factory import create_llm_provider
from app.mcp.client import CallRecord, McpClient, record_call
from app.orchestration.checkpointer import MissionCheckpointer
from app.orchestration.graph import GraphNodes
from app.services.audit import AuditLog
from app.services.hotspots import HotspotService
from app.services.mission_events import MissionEvents
from app.services.mission_report import load_report_records
from app.services.mission_runner import MissionRunner
from app.simulation.clock import SimClock


async def _seed_hotspots(app: FastAPI) -> None:
    """Store the synthetic incidents if the table is empty. The app starts without Postgres too."""
    try:
        async with app.state.session_factory() as session:
            await app.state.hotspot_service.seed_if_empty(session)
    except Exception:  # noqa: BLE001 - any failure here must not stop the app from starting
        logging.getLogger(__name__).warning("could not seed hotspots", exc_info=True)


async def _recover_missions(app: FastAPI) -> None:
    """Prepare the checkpointer, then continue missions a crash left. Works without Postgres."""
    try:
        await app.state.mission_runner.prepare()
        await app.state.mission_runner.recover()
    except Exception:  # noqa: BLE001 - any failure here must not stop the app from starting
        logging.getLogger(__name__).warning("could not recover missions", exc_info=True)


def create_app(settings: Settings | None = None, nodes: GraphNodes | None = None) -> FastAPI:
    """Build the FastAPI application; `nodes` replaces the mission graph's nodes (for tests)."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Neither client connects here, so the app starts even if Postgres or Ollama is down.
        app.state.engine = create_engine(settings.database_url)
        app.state.session_factory = async_sessionmaker(app.state.engine, expire_on_commit=False)
        app.state.http_client = httpx.AsyncClient()
        app.state.sim_clock = SimClock(settings.sim_speed)
        audit = AuditLog(app.state.session_factory)
        app.state.audit_log = audit
        events = MissionEvents(audit)
        app.state.mission_events = events

        def record_and_publish(record: CallRecord) -> None:
            """Log an MCP call as before, and tell the mission that made it."""
            record_call(record)
            events.record_tool_call(record)

        app.state.mcp_client = McpClient(settings.mcp_satellite_ops_url, record=record_and_publish)
        app.state.hotspot_service = HotspotService(
            app.state.http_client, settings.firms_map_key, settings.data_dir
        )
        # Neither the model nor the MCP server is contacted until a mission needs them.
        graph_nodes = nodes or build_nodes(
            create_llm_provider(settings),
            app.state.mcp_client.langchain_tools,
            partial(load_report_records, app.state.session_factory),
        )
        app.state.mission_runner = MissionRunner(
            app.state.session_factory,
            MissionCheckpointer(settings.database_url),
            graph_nodes,
            events,
            audit,
        )
        await _seed_hotspots(app)
        # In the background: with Postgres down this waits for its timeout, and startup must not.
        app.state.recovery_task = asyncio.create_task(_recover_missions(app))
        yield
        app.state.recovery_task.cancel()
        await asyncio.gather(app.state.recovery_task, return_exceptions=True)
        await app.state.mission_runner.close()
        await app.state.audit_log.close()
        await app.state.http_client.aclose()
        await app.state.engine.dispose()

    app = FastAPI(title="ENDURANCE", version="0.1.0", lifespan=lifespan)
    app.dependency_overrides[get_settings] = lambda: settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(fleet.router)
    app.include_router(sim.router)
    app.include_router(hotspots.router)
    app.include_router(missions.router)
    app.include_router(internal.router)
    return app


app = create_app()
