"""Unit tests for turning satellite rows into located fleet entries."""

import pytest

from app.services.fleet import locate, to_state
from app.simulation.engine import SatelliteState
from tests.factories import orion


def test_to_state_copies_orbit_and_resources() -> None:
    state = to_state(orion(battery_pct=42.0, storage_pct=15.0))

    assert state == SatelliteState(
        inclination_deg=65.0,
        raan_deg=0.0,
        period_min=95.0,
        phase_rad=0.0,
        footprint_radius_deg=8.0,
        battery_pct=42.0,
        storage_pct=15.0,
    )


def test_locate_puts_orion_over_its_ascending_node_at_sim_time_zero() -> None:
    located = locate(orion(), 0.0)

    assert (located.position.lat_deg, located.position.lon_deg) == pytest.approx((0.0, 0.0))


def test_locate_reaches_inclination_a_quarter_period_later() -> None:
    located = locate(orion(), 95.0 / 4)

    assert located.position.lat_deg == pytest.approx(65.0)


def test_locate_keeps_profile_resources_and_simulated_label() -> None:
    located = locate(orion(battery_pct=42.0), 0.0)

    assert (located.callsign, located.battery_pct, located.simulated) == ("ORN-01", 42.0, True)
