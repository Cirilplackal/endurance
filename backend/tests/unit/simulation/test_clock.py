"""Unit tests for the sim clock, with an injected real-time source."""

from datetime import UTC, datetime, timedelta

import pytest

from app.simulation.clock import SimClock, sim_datetime, sim_minutes_at
from app.simulation.constants import SIM_EPOCH


def test_sim_time_is_zero_at_the_epoch() -> None:
    assert sim_minutes_at(SIM_EPOCH, speed=1.0) == 0.0


def test_one_real_second_is_one_sim_minute_at_speed_1() -> None:
    assert sim_minutes_at(SIM_EPOCH + timedelta(seconds=90), speed=1.0) == 90.0


def test_sim_time_scales_with_speed() -> None:
    assert sim_minutes_at(SIM_EPOCH + timedelta(seconds=90), speed=4.0) == 360.0


def test_sim_datetime_adds_sim_minutes_to_the_epoch() -> None:
    assert sim_datetime(1440.0) == datetime(2026, 1, 2, tzinfo=UTC)


def test_clock_reads_the_injected_time_source() -> None:
    clock = SimClock(speed=2.0, now=lambda: SIM_EPOCH + timedelta(seconds=30))

    assert clock.now_min() == 60.0


def test_clock_advances_between_reads() -> None:
    instants = iter([SIM_EPOCH + timedelta(seconds=10), SIM_EPOCH + timedelta(seconds=13)])
    clock = SimClock(speed=1.0, now=lambda: next(instants))

    assert clock.now_min() < clock.now_min()


def test_clock_rejects_zero_speed() -> None:
    with pytest.raises(ValueError, match="speed"):
        SimClock(speed=0.0)
