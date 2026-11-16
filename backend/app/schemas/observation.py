"""Schemas for POST /internal/observations. See docs/contracts.md, sections 4, 6 and 7."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.mission import SensorType


class ObservationRequest(BaseModel):
    """A capture to simulate: which satellite, which hotspot, and when."""

    # Optional in Sprint 3: nothing is stored, so there is no mission to attach it to yet.
    mission_id: int | None = Field(default=None, gt=0)
    satellite_id: int = Field(gt=0)
    hotspot_id: int = Field(gt=0)
    # Sim time of the capture, in minutes since the sim epoch.
    at_min: float = Field(allow_inf_nan=False)


class ObservationPreview(BaseModel):
    """The simulated result of a capture. Nothing is stored and no resources are used."""

    mission_id: int | None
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
    # False until the observations table arrives in Sprint 5.
    persisted: Literal[False] = False
