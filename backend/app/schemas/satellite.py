"""Satellite schemas: the seed profile and the API view. See docs/contracts.md, sections 2-4."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.mission import SensorType


class SatelliteStatus(StrEnum):
    """Whether a satellite can accept a new assignment."""

    AVAILABLE = "available"
    TASKED = "tasked"
    OFFLINE = "offline"


class SatelliteProfile(BaseModel):
    """Static identity and circular-orbit elements of one satellite, as stored in seed data."""

    model_config = ConfigDict(extra="forbid")

    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=50)
    callsign: str = Field(min_length=1, max_length=10)
    capability: str = Field(min_length=1, max_length=50)
    sensor_type: SensorType
    inclination_deg: float = Field(ge=0, le=180)
    raan_deg: float = Field(ge=0, lt=360)
    period_min: float = Field(gt=0)
    phase_rad: float
    altitude_km: float = Field(gt=0)
    # Angular radius of the sensor footprint on the ground, in degrees.
    footprint_radius_deg: float = Field(gt=0, le=90)


class SatelliteRead(SatelliteProfile):
    """A satellite as returned by the API: profile plus live status and resources."""

    model_config = ConfigDict(from_attributes=True, extra="ignore")

    status: SatelliteStatus
    # Percent, 0-100.
    battery_pct: float = Field(ge=0, le=100)
    storage_pct: float = Field(ge=0, le=100)
    updated_at: datetime
    # The whole fleet is simulated; the label is part of every response.
    simulated: Literal[True] = True
