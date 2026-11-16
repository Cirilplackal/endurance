"""Response schema for GET /sim/clock. See docs/contracts.md, section 6."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SimClockResponse(BaseModel):
    """The backend sim clock: enough for a client to derive sim time from the real clock."""

    # Sim minutes since `epoch` at the moment of the response.
    sim_time_min: float
    # Simulated minutes per real second.
    speed: float = Field(gt=0)
    # Sim time 0, UTC.
    epoch: datetime
    simulated: Literal[True] = True
