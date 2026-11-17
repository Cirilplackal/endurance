"""Shared mission runner, created once at startup."""

from fastapi import Request

from app.services.mission_runner import MissionRunner


def get_mission_runner(request: Request) -> MissionRunner:
    """FastAPI dependency: the mission runner created at startup."""
    runner: MissionRunner = request.app.state.mission_runner
    return runner
