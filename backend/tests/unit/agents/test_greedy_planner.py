"""Tests for the greedy fallback planner, including a generated check that it is always safe."""

import random

import pytest

from app.agents.greedy_planner import NOTHING_TO_DO, plan_greedy
from app.agents.safety import SatelliteSnapshot, validate_plan
from app.schemas.hotspot import HotspotRead
from app.schemas.mission import MissionSpec, SensorType
from app.schemas.satellite import SatelliteStatus
from app.simulation.constants import MAX_PLAN_ASSIGNMENTS
from app.simulation.engine import SatelliteState
from app.simulation.pass_finder import Pass, PassSatellite, PassTarget, find_passes
from tests.unit.agents.helpers import T0, hotspot, make_pass, sat, spec

THERMAL = SensorType.THERMAL
OPTICAL = SensorType.OPTICAL


class TestChoices:
    def test_it_labels_the_plan_as_the_greedy_fallback(self) -> None:
        result = plan_greedy(spec(), [sat()], [make_pass()], [hotspot()])

        assert result.planner == "greedy_fallback"

    def test_it_takes_the_earliest_pass(self) -> None:
        passes = [make_pass(start_min=T0 + 50), make_pass(start_min=T0 + 10)]

        result = plan_greedy(spec(), [sat()], passes, [hotspot()])

        assert [a.start_min for a in result.assignments] == [T0 + 10]

    def test_it_plans_the_strongest_hotspot_first(self) -> None:
        hotspots = [hotspot(1, 340.0), hotspot(2, 390.0), hotspot(3, 360.0)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + h.id) for h in hotspots]

        result = plan_greedy(spec(), [sat()], passes, hotspots)

        assert [a.hotspot_id for a in result.assignments] == [2, 3, 1]

    def test_equal_brightness_is_broken_by_confidence_then_id(self) -> None:
        hotspots = [hotspot(3, 350.0, 0.5), hotspot(2, 350.0, 0.9), hotspot(1, 350.0, 0.5)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0) for h in hotspots]

        result = plan_greedy(spec(), [sat()], passes, hotspots)

        assert [a.hotspot_id for a in result.assignments] == [2, 1, 3]

    def test_it_asks_for_each_required_capability_on_each_hotspot(self) -> None:
        satellites = [sat(1, THERMAL), sat(2, OPTICAL)]
        passes = [
            make_pass(sat_id=1, sensor="thermal", start_min=T0 + 5),
            make_pass(sat_id=2, sensor="optical", start_min=T0 + 20),
        ]

        result = plan_greedy(spec(THERMAL, OPTICAL), satellites, passes, [hotspot()])

        assert [(a.satellite_id, a.start_min) for a in result.assignments] == [
            (1, T0 + 5),
            (2, T0 + 20),
        ]

    def test_a_capability_asked_for_twice_is_planned_once(self) -> None:
        result = plan_greedy(spec(THERMAL, THERMAL), [sat()], [make_pass()], [hotspot()])

        assert len(result.assignments) == 1

    def test_it_ignores_passes_of_a_sensor_that_was_not_asked_for(self) -> None:
        passes = [make_pass(sat_id=2, sensor="radar")]

        result = plan_greedy(spec(THERMAL), [sat(1), sat(2, SensorType.RADAR)], passes, [hotspot()])

        assert result.assignments == []

    def test_it_skips_a_satellite_that_is_offline_or_tasked(self) -> None:
        for status in (SatelliteStatus.OFFLINE, SatelliteStatus.TASKED):
            result = plan_greedy(spec(), [sat(status=status)], [make_pass()], [hotspot()])

            assert result.assignments == []

    def test_it_falls_to_the_next_pass_when_the_earliest_would_break_the_plan(self) -> None:
        # The first pass belongs to a satellite with 11 percent battery; the second is fine.
        satellites = [sat(1, THERMAL, battery=11.0), sat(2, THERMAL, battery=100.0)]
        passes = [make_pass(sat_id=1, start_min=T0), make_pass(sat_id=2, start_min=T0 + 30)]

        result = plan_greedy(spec(), satellites, passes, [hotspot()])

        assert [(a.satellite_id, a.start_min) for a in result.assignments] == [(2, T0 + 30)]

    def test_each_assignment_has_a_one_sentence_reason_naming_the_hotspot(self) -> None:
        passes = [make_pass(hotspot_id=7)]
        result = plan_greedy(spec(), [sat()], passes, [hotspot(7, 350.0, 0.8)])

        reason = result.assignments[0].reason
        assert "hotspot 7" in reason
        assert "350 K" in reason
        assert "80%" in reason
        assert reason.count(". ") == 0
        assert reason.endswith(".")

    def test_the_summary_counts_observations_and_hotspots(self) -> None:
        hotspots = [hotspot(1), hotspot(2)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + h.id) for h in hotspots]

        result = plan_greedy(spec(), [sat()], passes, hotspots)

        assert result.summary.startswith("2 observations of 2 hotspots")


class TestLimits:
    def test_it_stops_at_the_maximum_number_of_assignments(self) -> None:
        hotspots = [hotspot(i, 400.0 - i) for i in range(1, 31)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + h.id) for h in hotspots]

        result = plan_greedy(spec(), [sat()], passes, hotspots)

        assert len(result.assignments) == MAX_PLAN_ASSIGNMENTS == 12
        # The strongest twelve, in strength order.
        assert [a.hotspot_id for a in result.assignments] == list(range(1, 13))

    def test_it_stops_when_the_battery_runs_out(self) -> None:
        # 20 percent allows three captures (17, 14, 11) and not a fourth (8).
        hotspots = [hotspot(i, 400.0 - i) for i in range(1, 8)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + h.id) for h in hotspots]

        result = plan_greedy(spec(), [sat(battery=20.0)], passes, hotspots)

        assert len(result.assignments) == 3

    def test_it_stops_when_storage_runs_out(self) -> None:
        hotspots = [hotspot(i, 400.0 - i) for i in range(1, 8)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + h.id) for h in hotspots]

        result = plan_greedy(spec(), [sat(storage=85.0)], passes, hotspots)

        assert len(result.assignments) == 3


class TestEmptyAndDeterministic:
    def test_with_no_usable_pass_it_returns_an_empty_plan(self) -> None:
        result = plan_greedy(spec(), [sat()], [], [hotspot()])

        assert result.assignments == []
        assert result.summary == NOTHING_TO_DO
        assert result.planner == "greedy_fallback"

    @pytest.mark.parametrize(
        ("satellites", "passes", "hotspots"),
        [
            ([], [make_pass()], [hotspot()]),
            ([sat()], [make_pass()], []),
            ([], [], []),
        ],
        ids=["no satellites", "no hotspots", "nothing at all"],
    )
    def test_it_never_raises_on_empty_inputs(
        self,
        satellites: list[SatelliteSnapshot],
        passes: list[Pass],
        hotspots: list[HotspotRead],
    ) -> None:
        assert plan_greedy(spec(), satellites, passes, hotspots).assignments == []

    def test_the_same_inputs_always_give_the_same_plan(self) -> None:
        hotspots = [hotspot(i, 350.0 + i) for i in range(1, 6)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + 7 * h.id) for h in hotspots]
        args = (spec(), [sat()], passes, hotspots)

        assert plan_greedy(*args) == plan_greedy(*args)

    def test_the_order_of_the_inputs_does_not_change_the_plan(self) -> None:
        hotspots = [hotspot(i, 350.0 + i) for i in range(1, 6)]
        passes = [make_pass(hotspot_id=h.id, start_min=T0 + 7 * h.id) for h in hotspots]

        forward = plan_greedy(spec(), [sat()], passes, hotspots)
        backward = plan_greedy(spec(), [sat()], passes[::-1], hotspots[::-1])

        assert forward == backward


Case = tuple[MissionSpec, list[SatelliteSnapshot], list[Pass], list[HotspotRead]]


def _generated_case(seed: int) -> Case:
    """A reproducible random fleet, hotspots and passes. The seed fixes every value."""
    rng = random.Random(seed)
    sensors = list(SensorType)
    satellites = [
        SatelliteSnapshot(
            id=i,
            sensor_type=rng.choice(sensors),
            status=rng.choice(
                [SatelliteStatus.AVAILABLE] * 6 + [SatelliteStatus.OFFLINE, SatelliteStatus.TASKED]
            ),
            battery_pct=rng.uniform(0, 100),
            storage_pct=rng.uniform(0, 100),
        )
        for i in range(1, rng.randint(1, 5) + 1)
    ]
    hotspots = [
        hotspot(i, rng.uniform(300, 400), rng.random()) for i in range(1, rng.randint(0, 20) + 1)
    ]
    passes = [
        make_pass(s.id, h.id, rng.uniform(0, 1440), s.sensor_type.value)
        for s in satellites
        for h in hotspots
        for _ in range(rng.randint(0, 3))
    ]
    wanted = rng.sample(sensors, rng.randint(1, 4))
    return spec(*wanted), satellites, passes, hotspots


@pytest.mark.parametrize("seed", range(300))
def test_every_generated_plan_passes_the_safety_check(seed: int) -> None:
    mission, satellites, passes, hotspots = _generated_case(seed)

    result = plan_greedy(mission, satellites, passes, hotspots)

    report = validate_plan(mission, result, satellites, passes)
    assert report.passed, report.issues
    assert len(result.assignments) <= MAX_PLAN_ASSIGNMENTS
    assert result == plan_greedy(mission, satellites, passes, hotspots)


def test_the_generated_cases_include_real_plans_and_empty_ones() -> None:
    sizes = [len(plan_greedy(*_generated_case(seed)).assignments) for seed in range(300)]

    assert any(size == 0 for size in sizes)
    assert any(size >= 5 for size in sizes)
    assert max(sizes) <= MAX_PLAN_ASSIGNMENTS


def test_a_plan_from_the_real_fleet_and_real_passes_is_safe() -> None:
    """The seed fleet and the pass finder over one day, with hotspots in northern California."""
    fleet = [
        (1, "optical", SatelliteState(65, 0, 95, 0.0)),
        (2, "radar", SatelliteState(72, 45, 98, 1.6)),
        (3, "thermal", SatelliteState(60, 90, 92, 3.1)),
        (4, "weather", SatelliteState(78, 135, 101, 4.7)),
    ]
    spots = [(i, 40.0 + 0.3 * i, -122.0 + 0.2 * i) for i in range(1, 6)]
    passes = find_passes(
        [PassSatellite(i, kind, state) for i, kind, state in fleet],
        [PassTarget(i, lat, lon) for i, lat, lon in spots],
        start_min=0.0,
        window_min=1440.0,
    )
    satellites = [sat(i, SensorType(kind)) for i, kind, _ in fleet]
    hotspots = [hotspot(i, 350.0 + i) for i, _, _ in spots]
    mission = spec(THERMAL, OPTICAL, SensorType.RADAR)

    result = plan_greedy(mission, satellites, passes, hotspots)

    assert passes
    assert result.assignments
    assert validate_plan(mission, result, satellites, passes).passed
