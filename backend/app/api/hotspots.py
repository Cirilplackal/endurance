"""Router for GET /hotspots."""

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppError
from app.core.hotspots import get_hotspot_service
from app.geospatial.bbox import Bbox
from app.schemas.geo import validate_bbox
from app.schemas.hotspots_response import HotspotsResponse
from app.services.hotspots import HotspotService

router = APIRouter(prefix="/hotspots", tags=["hotspots"])

# Hotspots returned at most, strongest first.
LIMIT = 200


def _parse_bbox(
    bbox: Annotated[
        str | None,
        Query(description="Region as `west,south,east,north` in degrees. Refreshes that region."),
    ] = None,
) -> Bbox | None:
    """Parse `?bbox=w,s,e,n`; a bad value is a 422 in the common error shape."""
    if bbox is None:
        return None
    try:
        parts = tuple(float(part) for part in bbox.split(","))
        if len(parts) != 4:
            raise ValueError("bbox needs four numbers: west,south,east,north")
        if not all(math.isfinite(part) for part in parts):
            raise ValueError("bbox values must be finite numbers")
        return validate_bbox((parts[0], parts[1], parts[2], parts[3]))
    except ValueError as exc:
        raise AppError("validation_error", f"query.bbox: {exc}", 422) from exc


@router.get("")
async def read_hotspots(
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[HotspotService, Depends(get_hotspot_service)],
    bbox: Annotated[Bbox | None, Depends(_parse_bbox)],
) -> HotspotsResponse:
    """Return hotspots; with `bbox`, refresh that region first (FIRMS, else synthetic)."""
    if bbox is not None:
        outcome = await service.refresh(session, bbox)
        # Only the source just used, so real and synthetic fires are never mixed in one region.
        hotspots = await service.list_hotspots(session, bbox, LIMIT, outcome.source)
        return HotspotsResponse(retrieved_at=outcome.at, hotspots=hotspots)
    # Without a region nothing is fetched: this is only what is already stored.
    hotspots = await service.list_hotspots(session, None, LIMIT)
    latest = max((h.retrieved_at for h in hotspots), default=None)
    return HotspotsResponse(retrieved_at=latest, hotspots=hotspots)
