"""Unit tests for the pass finder, against a hand-built scenario with a known crossing."""

import time

import pytest

from app.simulation.engine import (
    GroundPoint,
    SatelliteState,
    angular_distance_deg,
    in_footprint,
    position,
)
from app.simulation.pass_finder import Pass, PassSatellite, PassTarget, find_passes

STEP_MIN = 0.5

# Equatorial orbit: it stays on latitude 0 and its longitude advances 3.6 - 0.25 = 3.35
# degrees per minute (360 degrees in 100 minutes, minus Earth's rotation).
EQUATORIAL = PassSatellite(
    id=1,
    sensor_type="optical",
    state=SatelliteState(inclination_deg=0, raan_deg=0, period_min=100, phase_rad=0),
)
# Longitude 100 degrees is inside the 8 degree footprint from 92 to 108 degrees, which the
# satellite reaches at 92 / 3.35 = 27.46 minutes and leaves at 108 / 3.35 = 32.24 minutes.
ON_TRACK = PassTarget(id=10, lat_deg=0.0, lon_deg=100.0)
EXPECTED_START_MIN = 92 / 3.35
EXPECTED_END_MIN = 108 / 3.35

# The fleet seed from docs/contracts.md.
FLEET = [
    PassSatellite(1, "optical", SatelliteState(65, 0, 95, 0.0)),
    PassSatellite(2, "radar", SatelliteState(72, 45, 98, 1.6)),
    PassSatellite(3, "thermal", SatelliteState(60, 90, 92, 3.1)),
    PassSatellite(4, "weather", SatelliteState(78, 135, 101, 4.7)),
]


def _first_pass(passes: list[Pass]) -> Pass:
    assert passes, "expected at least one pass"
    return passes[0]


def test_known_crossing_is_found_within_one_step_of_the_expected_times() -> None:
    found = _first_pass(find_passes([EQUATORIAL], [ON_TRACK], 0.0, 60.0, STEP_MIN))

    assert found.start_min == pytest.approx(EXPECTED_START_MIN, abs=STEP_MIN)
    assert found.end_min == pytest.approx(EXPECTED_END_MIN, abs=STEP_MIN)
    assert (found.satellite_id, found.hotspot_id, found.sensor_type) == (1, 10, "optical")


def test_closest_approach_is_the_smallest_sampled_distance() -> None:
    found = _first_pass(find_passes([EQUATORIAL], [ON_TRACK], 0.0, 60.0, STEP_MIN))

    # The target is on the ground track, so the satellite passes within half a step of it.
    assert found.min_distance_deg <= 3.35 * STEP_MIN / 2 + 1e-9
    assert found.min_distance_deg >= 0.0


def test_target_is_outside_the_footprint_one_step_around_each_pass() -> None:
    found = _first_pass(find_passes([EQUATORIAL], [ON_TRACK], 0.0, 60.0, STEP_MIN))
    state = EQUATORIAL.state

    assert in_footprint(state, found.start_min, ON_TRACK.lat_deg, ON_TRACK.lon_deg)
    assert in_footprint(state, found.end_min, ON_TRACK.lat_deg, ON_TRACK.lon_deg)
    assert not in_footprint(state, found.start_min - STEP_MIN, ON_TRACK.lat_deg, ON_TRACK.lon_deg)
    assert not in_footprint(state, found.end_min + STEP_MIN, ON_TRACK.lat_deg, ON_TRACK.lon_deg)


def test_a_satellite_that_returns_gives_one_pass_per_visit() -> None:
    # The longitude cycle is 360 / 3.35 = 107.5 minutes, so a day holds about 13 passes.
    passes = find_passes([EQUATORIAL], [ON_TRACK], 0.0, 1440.0, STEP_MIN)

    assert 12 <= len(passes) <= 14
    starts = [p.start_min for p in passes]
    assert starts == sorted(starts)
    assert all(
        b - a == pytest.approx(360 / 3.35, abs=STEP_MIN)
        for a, b in zip(starts, starts[1:], strict=False)
    )


def test_pass_in_progress_at_window_start_begins_at_the_window_start() -> None:
    found = _first_pass(find_passes([EQUATORIAL], [ON_TRACK], 29.0, 30.0, STEP_MIN))

    assert found.start_min == 29.0
    assert found.end_min == pytest.approx(EXPECTED_END_MIN, abs=STEP_MIN)


def test_pass_cut_off_by_the_end_of_the_window_ends_at_the_last_step() -> None:
    found = _first_pass(find_passes([EQUATORIAL], [ON_TRACK], 0.0, 30.0, STEP_MIN))

    assert found.start_min == pytest.approx(EXPECTED_START_MIN, abs=STEP_MIN)
    assert found.end_min == 30.0


def test_pass_covering_the_whole_window_starts_and_ends_at_its_edges() -> None:
    found = _first_pass(find_passes([EQUATORIAL], [ON_TRACK], 29.0, 2.0, STEP_MIN))

    assert (found.start_min, found.end_min) == (29.0, 31.0)


def test_latitude_the_satellite_never_reaches_gives_no_pass() -> None:
    # ORION reaches 65 degrees latitude; with an 8 degree footprint it sees up to 73.
    arctic = PassTarget(id=11, lat_deg=85.0, lon_deg=0.0)

    assert find_passes(FLEET[:1], [arctic], 0.0, 1440.0, STEP_MIN) == []


def test_same_inputs_give_the_same_output() -> None:
    targets = [
        PassTarget(i, lat, lon) for i, (lat, lon) in enumerate([(40, -122), (-8, -60), (55, -115)])
    ]

    first = find_passes(FLEET, targets, 100.0, 600.0, STEP_MIN)
    second = find_passes(FLEET, targets, 100.0, 600.0, STEP_MIN)

    assert first == second


def test_passes_are_ordered_by_start_time() -> None:
    targets = [PassTarget(1, 40.0, -122.0), PassTarget(2, 0.0, 100.0), PassTarget(3, -30.0, 20.0)]

    passes = find_passes(FLEET, targets, 0.0, 1440.0, STEP_MIN)

    starts = [p.start_min for p in passes]
    assert starts == sorted(starts)
    assert len(passes) > 4


def test_every_pass_is_inside_the_footprint_at_the_edges_and_outside_one_step_beyond() -> None:
    targets = [PassTarget(1, 40.0, -122.0), PassTarget(2, 0.0, 100.0), PassTarget(3, -30.0, 20.0)]
    by_id = {t.id: t for t in targets}
    sats = {s.id: s for s in FLEET}
    window_start, window = 0.0, 1440.0

    passes = find_passes(FLEET, targets, window_start, window, STEP_MIN)

    assert passes
    for p in passes:
        state, target = sats[p.satellite_id].state, by_id[p.hotspot_id]
        assert p.min_distance_deg <= state.footprint_radius_deg
        assert in_footprint(state, p.start_min, target.lat_deg, target.lon_deg)
        assert in_footprint(state, p.end_min, target.lat_deg, target.lon_deg)
        if p.start_min > window_start:
            before = in_footprint(state, p.start_min - STEP_MIN, target.lat_deg, target.lon_deg)
            assert not before
        if p.end_min < window_start + window:
            after = in_footprint(state, p.end_min + STEP_MIN, target.lat_deg, target.lon_deg)
            assert not after


def test_min_distance_never_exceeds_the_distance_at_the_pass_edges() -> None:
    passes = find_passes(FLEET, [PassTarget(1, 40.0, -122.0)], 0.0, 1440.0, STEP_MIN)
    sats = {s.id: s for s in FLEET}

    for p in passes:
        state = sats[p.satellite_id].state
        target = GroundPoint(40.0, -122.0)
        edge = min(
            angular_distance_deg(position(state, p.start_min), target),
            angular_distance_deg(position(state, p.end_min), target),
        )
        assert p.min_distance_deg <= edge + 1e-9


def test_a_pass_is_reported_for_every_satellite_that_sees_the_target() -> None:
    passes = find_passes([EQUATORIAL, FLEET[0]], [ON_TRACK], 0.0, 60.0, STEP_MIN)

    assert {p.satellite_id for p in passes} == {1}


def test_no_targets_or_no_satellites_give_no_passes() -> None:
    assert find_passes(FLEET, [], 0.0, 100.0, STEP_MIN) == []
    assert find_passes([], [ON_TRACK], 0.0, 100.0, STEP_MIN) == []


def test_zero_window_checks_only_the_start_instant() -> None:
    found = find_passes([EQUATORIAL], [ON_TRACK], 29.0, 0.0, STEP_MIN)

    assert [(p.start_min, p.end_min) for p in found] == [(29.0, 29.0)]


def test_negative_window_is_rejected() -> None:
    with pytest.raises(ValueError, match="window_min"):
        find_passes(FLEET, [ON_TRACK], 0.0, -1.0, STEP_MIN)


def test_non_positive_step_is_rejected() -> None:
    with pytest.raises(ValueError, match="step_min"):
        find_passes(FLEET, [ON_TRACK], 0.0, 10.0, 0.0)


def test_defaults_search_a_full_day_in_half_minute_steps() -> None:
    passes = find_passes([EQUATORIAL], [ON_TRACK], 0.0)

    assert len(passes) >= 12
    assert passes[-1].end_min <= 1440.0


def test_four_satellites_fifty_targets_and_a_day_finish_in_under_a_second() -> None:
    targets = [
        PassTarget(i, lat_deg=-70 + (i * 37) % 141, lon_deg=-180 + (i * 53) % 360)
        for i in range(50)
    ]

    started = time.perf_counter()
    passes = find_passes(FLEET, targets, 0.0, 1440.0, 0.5)
    elapsed = time.perf_counter() - started

    assert passes
    assert elapsed < 1.0
