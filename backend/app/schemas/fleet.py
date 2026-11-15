"""Response schemas for GET /fleet and GET /fleet/{id}. See docs/contracts.md, section 6."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.satellite import SatelliteRead


class Position(BaseModel):
    """Point on the ground directly below a satellite, in degrees."""

    lat_deg: float = Field(ge=-90, le=90)
    lon_deg: float = Field(ge=-180, lt=180)


class FleetSatellite(SatelliteRead):
    """A satellite with its simulated position at the response's sim time."""

    position: Position


class FleetSatelliteResponse(FleetSatellite):
    """One satellite and the sim time (minutes since the sim epoch) its position is for."""

    sim_time_min: float


class FleetResponse(BaseModel):
    """The whole fleet at one sim time (minutes since the sim epoch)."""

    sim_time_min: float
    simulated: Literal[True] = True
    satellites: list[FleetSatellite]
