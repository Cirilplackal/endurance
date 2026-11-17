"""Observation schemas: the internal capture route and a mission's stored captures.

See docs/contracts.md, sections 4, 6 and 7.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.mission import SensorType


class ObservationRequest(BaseModel):
    """A capture to simulate: which satellite, which hotspot, and when."""

    # With a mission the capture is stored and charged; without one it is only a preview.
    mission_id: int | None = Field(default=None, gt=0)
    satellite_id: int = Field(gt=0)
    hotspot_id: int = Field(gt=0)
    # Sim time of the capture, in minutes since the sim epoch.
    at_min: float = Field(allow_inf_nan=False)


class ObservationResult(BaseModel):
    """The simulated result of a capture.

    With a `mission_id` the capture is stored and its resources are charged (`persisted` is true,
    `observation_id` is the stored row). Without one it is a preview: nothing is stored.
    """

    mission_id: int | None
    # The stored row; null for a preview.
    observation_id: int | None = None
    satellite_id: int
    sensor_type: SensorType
    hotspot_id: int
    captured_at_min: float
    # Ground position of the satellite at capture time, in degrees.
    footprint_lat: float
    footprint_lon: float
    # Sensor-specific values; see docs/contracts.md, section 4.
    reading: dict[str, float | bool]
    confidence: float = Field(ge=0, le=1)
    data_size_mb: float
    simulated: Literal[True] = True
    persisted: bool = False


class ObservationRead(BaseModel):
    """A stored capture with the satellite callsign and the hotspot position joined in."""

    id: int
    mission_id: int
    satellite_id: int
    callsign: str
    sensor_type: SensorType
    hotspot_id: int
    # Hotspot position, in degrees.
    hotspot_lat: float
    hotspot_lon: float
    # Sim minutes since the sim epoch.
    captured_at_min: float
    # Ground position of the satellite at capture time, in degrees.
    footprint_lat: float
    footprint_lon: float
    reading: dict[str, float | bool]
    confidence: float = Field(ge=0, le=1)
    data_size_mb: float
    simulated: Literal[True] = True
    # UTC time the row was stored.
    created_at: datetime


class ObservationList(BaseModel):
    """Response of GET /missions/{id}/observations: captures in time order."""

    observations: list[ObservationRead]
