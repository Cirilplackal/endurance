"""Router for GET /fleet and GET /fleet/{id}."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.sim_clock import get_sim_clock
from app.schemas.fleet import FleetResponse, FleetSatelliteResponse
from app.services import fleet as fleet_service
from app.simulation.clock import SimClock

router = APIRouter(prefix="/fleet", tags=["fleet"])

# Rejecting NaN and infinity keeps the position maths and the JSON response well defined.
AtQuery = Annotated[
    float | None,
    Query(
        allow_inf_nan=False,
        description="Sim time in minutes since the sim epoch. Defaults to the current sim time.",
    ),
]
Session = Annotated[AsyncSession, Depends(get_session)]
Clock = Annotated[SimClock, Depends(get_sim_clock)]


def _sim_time_min(at: float | None, clock: SimClock) -> float:
    return clock.now_min() if at is None else at


@router.get("")
async def read_fleet(session: Session, clock: Clock, at: AtQuery = None) -> FleetResponse:
    """Return all satellites with their simulated positions and resources."""
    return await fleet_service.list_fleet(session, _sim_time_min(at, clock))


@router.get("/{satellite_id}")
async def read_fleet_satellite(
    satellite_id: int, session: Session, clock: Clock, at: AtQuery = None
) -> FleetSatelliteResponse:
    """Return one satellite with its simulated position; 404 if the ID is unknown."""
    return await fleet_service.get_fleet_satellite(session, satellite_id, _sim_time_min(at, clock))
