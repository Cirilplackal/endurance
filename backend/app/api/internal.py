"""Internal routes, called only by the MCP server. Not part of the operator API."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.hotspots import get_hotspot_service
from app.core.sim_clock import get_sim_clock
from app.schemas.observation import ObservationPreview, ObservationRequest
from app.schemas.passes import PassesResponse, PassRequest
from app.services import observations as observations_service
from app.services import passes as passes_service
from app.services.hotspots import HotspotService
from app.simulation.clock import SimClock

router = APIRouter(prefix="/internal", tags=["internal"])


@router.post("/passes")
async def read_passes(
    request: PassRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    hotspots: Annotated[HotspotService, Depends(get_hotspot_service)],
    clock: Annotated[SimClock, Depends(get_sim_clock)],
) -> PassesResponse:
    """Return candidate passes over the strongest hotspots in a region, ordered by start time."""
    return await passes_service.find_region_passes(
        session, hotspots, clock, request.region_bbox, request.window_min
    )


@router.post("/observations")
async def create_observation(
    request: ObservationRequest, session: Annotated[AsyncSession, Depends(get_session)]
) -> ObservationPreview:
    """Simulate one capture; 409 if the hotspot is out of the footprint or the satellite cannot."""
    return await observations_service.preview_observation(session, request)
