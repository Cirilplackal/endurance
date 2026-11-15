"""Sim clock: converts real time to simulated minutes since `SIM_EPOCH`, scaled by SIM_SPEED.

Sim time depends only on the real instant and the speed, so it survives a restart.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.simulation.constants import SIM_EPOCH


def _utc_now() -> datetime:
    return datetime.now(UTC)


def sim_minutes_at(real_time: datetime, speed: float) -> float:
    """Return sim minutes at `real_time`; `speed` is simulated minutes per real second."""
    return (real_time - SIM_EPOCH).total_seconds() * speed


def sim_datetime(t_min: float) -> datetime:
    """Return the simulated UTC timestamp for sim time `t_min` (minutes)."""
    return SIM_EPOCH + timedelta(minutes=t_min)


class SimClock:
    """Reads the current sim time; the real-time source is injected so tests stay deterministic."""

    def __init__(self, speed: float, now: Callable[[], datetime] = _utc_now) -> None:
        if speed <= 0:
            raise ValueError("speed must be positive")
        # Simulated minutes per real second.
        self.speed = speed
        self._now = now

    def now_min(self) -> float:
        """Return the current sim time in minutes since the sim epoch."""
        return sim_minutes_at(self._now(), self.speed)
