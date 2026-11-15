"""Unit tests for satellite positions, footprints and resource rules."""

import math
from dataclasses import replace

import pytest

from app.simulation.engine import (
    GroundPoint,
    SatelliteState,
    angular_distance_deg,
    apply_capture,
    can_capture,
    in_footprint,
    position,
    recharge,
    wrap_longitude_deg,
)

# The fleet seed from docs/contracts.md: inclination (deg), RAAN (deg), period (min), phase (rad).
ORION = SatelliteState(inclination_deg=65, raan_deg=0, period_min=95, phase_rad=0)
TARS = SatelliteState(inclination_deg=72, raan_deg=45, period_min=98, phase_rad=1.6)
PEGASUS = SatelliteState(inclination_deg=60, raan_deg=90, period_min=92, phase_rad=3.1)
OBLIVION = SatelliteState(inclination_deg=78, raan_deg=135, period_min=101, phase_rad=4.7)
FLEET = [ORION, TARS, PEGASUS, OBLIVION]

# Sim time used where any instant would do, in minutes.
T_MIN = 137.5


def test_position_same_inputs_give_same_output() -> None:
    assert position(TARS, T_MIN) == position(TARS, T_MIN)


def test_position_starts_at_ascending_node_when_phase_is_zero() -> None:
    sat = replace(ORION, raan_deg=30)

    point = position(sat, 0)

    assert point == pytest.approx((0.0, 30.0))


def test_position_reaches_inclination_a_quarter_period_after_the_node() -> None:
    point = position(ORION, ORION.period_min / 4)

    assert point.lat_deg == pytest.approx(65.0)


@pytest.mark.parametrize("sat", FLEET)
def test_latitude_never_exceeds_inclination(sat: SatelliteState) -> None:
    # Sampled every half minute over a full simulated day.
    latitudes = [abs(position(sat, step * 0.5).lat_deg) for step in range(2881)]

    assert max(latitudes) <= sat.inclination_deg + 1e-9


@pytest.mark.parametrize("sat", FLEET)
def test_latitude_repeats_after_one_period(sat: SatelliteState) -> None:
    start = position(sat, T_MIN)
    later = position(sat, T_MIN + sat.period_min)

    assert later.lat_deg == pytest.approx(start.lat_deg)


@pytest.mark.parametrize("sat", FLEET)
def test_longitude_shifts_west_by_earth_rotation_after_one_period(sat: SatelliteState) -> None:
    start = position(sat, T_MIN)
    later = position(sat, T_MIN + sat.period_min)

    shift_deg = wrap_longitude_deg(later.lon_deg - start.lon_deg)
    assert shift_deg == pytest.approx(-0.25 * sat.period_min)


@pytest.mark.parametrize("sat", FLEET)
def test_longitude_stays_within_minus_180_and_180(sat: SatelliteState) -> None:
    longitudes = [position(sat, float(t_min)).lon_deg for t_min in range(1441)]

    assert all(-180.0 <= lon < 180.0 for lon in longitudes)


def test_position_is_defined_before_the_sim_epoch() -> None:
    back = position(ORION, -ORION.period_min / 4)

    assert back.lat_deg == pytest.approx(-65.0)


def test_wrap_longitude_maps_180_to_minus_180() -> None:
    assert wrap_longitude_deg(180.0) == -180.0


def test_angular_distance_is_zero_for_the_same_point() -> None:
    point = GroundPoint(34.0, -118.0)

    assert angular_distance_deg(point, point) == 0.0


def test_angular_distance_along_a_meridian_equals_latitude_difference() -> None:
    assert angular_distance_deg(GroundPoint(10.0, 20.0), GroundPoint(19.0, 20.0)) == pytest.approx(
        9.0
    )


def test_angular_distance_is_short_across_the_antimeridian() -> None:
    assert angular_distance_deg(GroundPoint(0.0, 179.0), GroundPoint(0.0, -179.0)) == pytest.approx(
        2.0
    )


def test_in_footprint_true_directly_below_the_satellite() -> None:
    below = position(TARS, T_MIN)

    assert in_footprint(TARS, T_MIN, below.lat_deg, below.lon_deg)


def test_in_footprint_false_9_degrees_away() -> None:
    # At the ascending node ORION is over (0, 0); move 9 degrees along the equator.
    assert not in_footprint(ORION, 0, 0.0, 9.0)


def test_in_footprint_true_7_degrees_away() -> None:
    assert in_footprint(ORION, 0, 0.0, 7.0)


def test_in_footprint_uses_the_satellites_own_radius() -> None:
    wide = replace(ORION, footprint_radius_deg=10)

    assert in_footprint(wide, 0, 0.0, 9.0)


def test_capture_costs_3_percent_battery_and_5_percent_storage() -> None:
    after = apply_capture(replace(ORION, battery_pct=80, storage_pct=20))

    assert (after.battery_pct, after.storage_pct) == (77, 25)


def test_capture_does_not_change_the_original_state() -> None:
    apply_capture(ORION)

    assert (ORION.battery_pct, ORION.storage_pct) == (100, 0)


def test_capture_keeps_resources_within_0_and_100_percent() -> None:
    after = apply_capture(replace(ORION, battery_pct=2, storage_pct=97))

    assert (after.battery_pct, after.storage_pct) == (0, 100)


def test_recharge_adds_0_04_percent_per_minute() -> None:
    after = recharge(replace(ORION, battery_pct=50), 100)

    assert after.battery_pct == pytest.approx(54.0)


def test_recharge_is_capped_at_100_percent() -> None:
    after = recharge(replace(ORION, battery_pct=99), 1000)

    assert after.battery_pct == 100


def test_recharge_rejects_negative_duration() -> None:
    with pytest.raises(ValueError, match="dt_min"):
        recharge(ORION, -1)


def test_can_capture_with_full_battery_and_empty_storage() -> None:
    assert can_capture(ORION)


def test_capture_blocked_at_10_percent_battery() -> None:
    assert not can_capture(replace(ORION, battery_pct=10))


def test_capture_allowed_just_above_10_percent_battery() -> None:
    assert can_capture(replace(ORION, battery_pct=math.nextafter(10, 11)))


def test_capture_blocked_when_storage_full() -> None:
    assert not can_capture(replace(ORION, storage_pct=100))


def test_capture_allowed_just_below_full_storage() -> None:
    assert can_capture(replace(ORION, storage_pct=99.9))
