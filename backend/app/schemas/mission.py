"""Mission schemas shared by the API and the agents. See docs/contracts.md, section 5."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SensorType(StrEnum):
    """Sensor carried by a satellite; also the capability a mission can ask for."""

    OPTICAL = "optical"
    RADAR = "radar"
    THERMAL = "thermal"
    WEATHER = "weather"


class MissionSpec(BaseModel):
    """Structured form of an operator's objective, produced by the commander agent."""

    objective: str = Field(min_length=1)
    # West, south, east, north in degrees. West may exceed east across the antimeridian.
    region_bbox: tuple[float, float, float, float]
    required_capabilities: list[SensorType] = Field(min_length=1)
    priority: Literal["low", "normal", "high"] = "normal"

    @field_validator("region_bbox")
    @classmethod
    def _bbox_is_on_earth(
        cls, bbox: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        """Reject boxes outside valid longitude and latitude ranges (degrees)."""
        west, south, east, north = bbox
        if not (-180 <= west <= 180 and -180 <= east <= 180):
            raise ValueError("longitudes must be between -180 and 180 degrees")
        if not (-90 <= south <= 90 and -90 <= north <= 90):
            raise ValueError("latitudes must be between -90 and 90 degrees")
        if south >= north:
            raise ValueError("south must be less than north")
        return bbox
