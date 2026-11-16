"""Response schema for GET /hotspots. See docs/contracts.md, section 6."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.hotspot import HotspotRead


class HotspotsResponse(BaseModel):
    """Hotspots, strongest first, each with its own `source`, `retrieved_at` and `simulated`."""

    # With a region: when it was refreshed. Without: the latest retrieval among stored rows.
    retrieved_at: datetime | None
    hotspots: list[HotspotRead]
