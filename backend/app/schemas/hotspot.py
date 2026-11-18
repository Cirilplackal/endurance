"""Hotspot schemas: a detected fire, as stored and as returned by the API.

See docs/contracts.md, section 4.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class HotspotSource(StrEnum):
    """Where a hotspot came from."""

    FIRMS = "firms"
    SYNTHETIC = "synthetic"


class HotspotCreate(BaseModel):
    """A hotspot before it is stored: what the FIRMS adapter and the synthetic loader produce."""

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    # Brightness temperature, in kelvin.
    brightness_k: float = Field(gt=0)
    # 0 (unlikely a fire) to 1 (certain).
    confidence: float = Field(ge=0, le=1)
    # UTC time of the satellite detection.
    detected_at: datetime
    source: HotspotSource
    # UTC time this record was fetched or generated.
    retrieved_at: datetime
    simulated: bool


class HotspotRead(HotspotCreate):
    """A stored hotspot as returned by the API, with its `source` and `retrieved_at`."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    # Sim minute of the earliest stored capture of this hotspot, from any mission; null if none.
    observed_at_min: float | None = None
