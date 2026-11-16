"""Mission schemas shared by the API and the agents. See docs/contracts.md, section 5."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.geo import RegionBbox


class SensorType(StrEnum):
    """Sensor carried by a satellite; also the capability a mission can ask for."""

    OPTICAL = "optical"
    RADAR = "radar"
    THERMAL = "thermal"
    WEATHER = "weather"


class MissionSpec(BaseModel):
    """Structured form of an operator's objective, produced by the commander agent."""

    objective: str = Field(min_length=1)
    region_bbox: RegionBbox
    required_capabilities: list[SensorType] = Field(min_length=1)
    priority: Literal["low", "normal", "high"] = "normal"
