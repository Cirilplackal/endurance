"""Shared sim clock, created once at startup from SIM_SPEED."""

from fastapi import Request

from app.simulation.clock import SimClock


def get_sim_clock(request: Request) -> SimClock:
    """FastAPI dependency: the sim clock created at startup."""
    clock: SimClock = request.app.state.sim_clock
    return clock
