"""Candidate passes: the fleet and the hotspots in a region, searched with the pass finder."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.geospatial.bbox import Bbox
from app.models import Satellite
from app.schemas.mission import SensorType
from app.schemas.passes import PassesResponse, PassRead
from app.schemas.satellite import SatelliteStatus
from app.services.fleet import to_state
from app.services.hotspots import HotspotService
from app.simulation.clock import SimClock
from app.simulation.constants import PASS_SEARCH_WINDOW_MIN
from app.simulation.pass_finder import PassSatellite, PassTarget, find_passes

# Hotspots searched per request, strongest first.
MAX_HOTSPOTS = 50


async def find_region_passes(
    session: AsyncSession,
    hotspots: HotspotService,
    clock: SimClock,
    bbox: Bbox,
    window_min: float | None = None,
) -> PassesResponse:
    """Return passes over the strongest hotspots in `bbox` for the next `window_min` minutes."""
    window = PASS_SEARCH_WINDOW_MIN if window_min is None else window_min
    start_min = clock.now_min()

    # 1. Offline satellites cannot take assignments, so they are not searched.
    rows = await session.execute(
        select(Satellite).where(Satellite.status != SatelliteStatus.OFFLINE).order_by(Satellite.id)
    )
    satellites = [PassSatellite(s.id, s.sensor_type.value, to_state(s)) for s in rows.scalars()]
    targets = [
        PassTarget(h.id, h.lat, h.lon)
        for h in await hotspots.list_hotspots(session, bbox, MAX_HOTSPOTS)
    ]

    # 2. The search is CPU-bound, so it runs off the event loop.
    found = await asyncio.to_thread(find_passes, satellites, targets, start_min, window)
    return PassesResponse(
        sim_time_min=start_min,
        window_min=window,
        passes=[
            PassRead(
                satellite_id=p.satellite_id,
                hotspot_id=p.hotspot_id,
                sensor_type=SensorType(p.sensor_type),
                start_min=p.start_min,
                end_min=p.end_min,
                min_distance_deg=p.min_distance_deg,
            )
            for p in found
        ],
    )
