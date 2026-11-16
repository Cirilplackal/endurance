"""Router for GET /sim/clock."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.sim_clock import get_sim_clock
from app.schemas.sim import SimClockResponse
from app.simulation.clock import SimClock
from app.simulation.constants import SIM_EPOCH

router = APIRouter(prefix="/sim", tags=["sim"])


@router.get("/clock")
async def read_sim_clock(clock: Annotated[SimClock, Depends(get_sim_clock)]) -> SimClockResponse:
    """Return the current sim time, the speed and the epoch, so clients can follow the clock."""
    return SimClockResponse(sim_time_min=clock.now_min(), speed=clock.speed, epoch=SIM_EPOCH)
