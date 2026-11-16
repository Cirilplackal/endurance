"""Schemas for POST /internal/passes. See docs/contracts.md, sections 6 and 7."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.geo import RegionBbox
from app.schemas.mission import SensorType
from app.simulation.constants import PASS_SEARCH_WINDOW_MIN


class PassRequest(BaseModel):
    """Where and how long to look for passes."""

    region_bbox: RegionBbox
    # Minutes to search from now; defaults to the 24 hour search window.
    window_min: float | None = Field(default=None, gt=0, le=PASS_SEARCH_WINDOW_MIN)


class PassRead(BaseModel):
    """One period in which a hotspot is inside a satellite's footprint."""

    satellite_id: int
    hotspot_id: int
    sensor_type: SensorType
    # Sim times in minutes since the sim epoch.
    start_min: float
    end_min: float
    # Closest sampled approach during the pass, in degrees.
    min_distance_deg: float


class PassesResponse(BaseModel):
    """Candidate passes ordered by `start_min`."""

    sim_time_min: float
    window_min: float
    simulated: Literal[True] = True
    passes: list[PassRead]
