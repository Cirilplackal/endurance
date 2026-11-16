"""Tests for the safety check: each issue code is triggered and not triggered."""

import pytest

from app.agents.safety import validate_plan
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteStatus
from tests.unit.agents.helpers import T0, assign, make_pass, plan, sat, spec

PASS = make_pass()
FAR = T0 + 1e6  # a gap long enough to recharge fully
LATER = T0 + 100
GOOD = plan(assign())


def _codes(report) -> list[tuple[int, str]]:  # type: ignore[no-untyped-def]
    return [(i.assignment_index, i.code) for i in report.issues]


class TestPassingPlans:
    def test_a_valid_plan_passes_with_no_issues(self) -> None:
        report = validate_plan(spec(), GOOD, [sat()], [PASS])

        assert report.passed is True
        assert report.issues == []

    def test_an_empty_plan_passes(self) -> None:
        assert validate_plan(spec(), plan(), [sat()], []).passed

    def test_the_report_fails_exactly_when_there_is_an_issue(self) -> None:
        report = validate_plan(spec(), GOOD, [sat(status=SatelliteStatus.OFFLINE)], [PASS])

        assert report.passed is False
        assert len(report.issues) == 1


class TestCapabilityMismatch:
    def test_triggers_when_the_sensor_was_not_asked_for(self) -> None:
        report = validate_plan(
            spec(SensorType.THERMAL), GOOD, [sat(sensor=SensorType.RADAR)], [PASS]
        )

        assert _codes(report) == [(0, "capability_mismatch")]
        assert "radar" in report.issues[0].detail
        assert "thermal" in report.issues[0].detail

    def test_does_not_trigger_when_the_sensor_is_one_of_those_asked_for(self) -> None:
        wanted = spec(SensorType.OPTICAL, SensorType.THERMAL)

        assert validate_plan(wanted, GOOD, [sat(sensor=SensorType.THERMAL)], [PASS]).passed


class TestMessages:
    def test_the_sensor_is_named_with_the_right_article(self) -> None:
        optical = validate_plan(spec(), GOOD, [sat(sensor=SensorType.OPTICAL)], [PASS])
        radar = validate_plan(spec(), GOOD, [sat(sensor=SensorType.RADAR)], [PASS])

        assert "carries an optical sensor" in optical.issues[0].detail
        assert "carries a radar sensor" in radar.issues[0].detail


class TestSatelliteUnavailable:
    @pytest.mark.parametrize("status", [SatelliteStatus.OFFLINE, SatelliteStatus.TASKED])
    def test_triggers_for_an_offline_or_tasked_satellite(self, status: SatelliteStatus) -> None:
        report = validate_plan(spec(), GOOD, [sat(status=status)], [PASS])

        assert _codes(report) == [(0, "satellite_unavailable")]
        assert status.value in report.issues[0].detail

    def test_triggers_for_a_satellite_that_is_not_in_the_fleet(self) -> None:
        report = validate_plan(spec(), plan(assign(sat_id=9)), [sat()], [make_pass(sat_id=9)])

        assert _codes(report) == [(0, "satellite_unavailable")]
        assert "not in the fleet" in report.issues[0].detail

    def test_does_not_trigger_for_an_available_satellite(self) -> None:
        assert validate_plan(spec(), GOOD, [sat(status=SatelliteStatus.AVAILABLE)], [PASS]).passed


class TestNoPass:
    def test_triggers_when_there_are_no_passes(self) -> None:
        report = validate_plan(spec(), GOOD, [sat()], [])

        assert _codes(report) == [(0, "no_pass")]

    @pytest.mark.parametrize(
        "wrong",
        [make_pass(sat_id=2), make_pass(hotspot_id=2), make_pass(start_min=T0 + 5.0)],
        ids=["other satellite", "other hotspot", "other time"],
    )
    def test_triggers_when_the_pass_is_for_something_else(self, wrong: object) -> None:
        report = validate_plan(spec(), GOOD, [sat(), sat(2)], [wrong])  # type: ignore[list-item]

        assert _codes(report) == [(0, "no_pass")]

    @pytest.mark.parametrize("offset", [0.0, 0.5, -0.5, 0.25])
    def test_does_not_trigger_within_one_search_step_of_a_pass(self, offset: float) -> None:
        assert validate_plan(spec(), plan(assign(start_min=T0 + offset)), [sat()], [PASS]).passed

    @pytest.mark.parametrize("offset", [0.51, -0.51, 1.0])
    def test_triggers_just_beyond_one_search_step(self, offset: float) -> None:
        report = validate_plan(spec(), plan(assign(start_min=T0 + offset)), [sat()], [PASS])

        assert _codes(report) == [(0, "no_pass")]


class TestLowBattery:
    def test_triggers_when_one_capture_would_bring_the_battery_to_the_minimum(self) -> None:
        # 13 percent minus the 3 percent capture cost is exactly the 10 percent minimum.
        report = validate_plan(spec(), GOOD, [sat(battery=13.0)], [PASS])

        assert _codes(report) == [(0, "low_battery")]
        assert "10.0%" in report.issues[0].detail

    def test_does_not_trigger_just_above_the_minimum(self) -> None:
        assert validate_plan(spec(), GOOD, [sat(battery=13.5)], [PASS]).passed

    def test_a_full_battery_is_fine(self) -> None:
        assert validate_plan(spec(), GOOD, [sat(battery=100.0)], [PASS]).passed

    def test_is_projected_across_the_whole_sequence(self) -> None:
        # 20 percent: 17, 14, 11 are fine; the fourth capture reaches 8. Each is fine alone.
        passes = [make_pass(hotspot_id=h, start_min=T0 + h) for h in range(1, 5)]
        four = plan(*(assign(hotspot_id=h, start_min=T0 + h) for h in range(1, 5)))

        report = validate_plan(spec(), four, [sat(battery=20.0)], passes)

        assert _codes(report) == [(3, "low_battery")]
        for single in four.assignments:
            assert validate_plan(spec(), plan(single), [sat(battery=20.0)], passes).passed

    def test_recharging_between_captures_can_save_a_plan(self) -> None:
        # 14 percent: first capture leaves 11. Without recharge the second leaves 8.
        passes = [
            make_pass(hotspot_id=1, start_min=T0),
            make_pass(hotspot_id=2, start_min=LATER),
        ]
        later = plan(assign(hotspot_id=1, start_min=T0), assign(hotspot_id=2, start_min=LATER))
        together = plan(assign(hotspot_id=1, start_min=T0), assign(hotspot_id=2, start_min=T0))

        assert validate_plan(spec(), later, [sat(battery=14.0)], passes).passed
        report = validate_plan(
            spec(),
            together,
            [sat(battery=14.0)],
            [make_pass(hotspot_id=1), make_pass(hotspot_id=2)],
        )
        assert _codes(report) == [(1, "low_battery")]

    def test_recharge_never_goes_above_one_hundred_percent(self) -> None:
        # A very long gap cannot bank more than 100 percent: 100 - 3 - 3 = 94, never 100 + gain.
        passes = [
            make_pass(hotspot_id=1, start_min=T0),
            make_pass(hotspot_id=2, start_min=FAR),
        ]
        far_apart = plan(assign(hotspot_id=1, start_min=T0), assign(hotspot_id=2, start_min=FAR))

        assert validate_plan(spec(), far_apart, [sat(battery=100.0)], passes).passed

    def test_each_satellite_has_its_own_battery(self) -> None:
        passes = [make_pass(sat_id=1), make_pass(sat_id=2)]
        both = plan(assign(sat_id=1), assign(sat_id=2))

        report = validate_plan(spec(), both, [sat(1, battery=13.0), sat(2, battery=100.0)], passes)

        assert _codes(report) == [(0, "low_battery")]


class TestStorageFull:
    def test_triggers_when_a_capture_would_pass_one_hundred_percent(self) -> None:
        report = validate_plan(spec(), GOOD, [sat(storage=100.0)], [PASS])

        assert _codes(report) == [(0, "storage_full")]
        assert "105%" in report.issues[0].detail

    def test_does_not_trigger_when_the_capture_fills_storage_exactly(self) -> None:
        assert validate_plan(spec(), GOOD, [sat(storage=95.0)], [PASS]).passed

    def test_is_projected_across_the_whole_sequence(self) -> None:
        # 90 percent: 95 and 100 are fine; the third capture reaches 105.
        passes = [make_pass(hotspot_id=h, start_min=T0 + h) for h in range(1, 4)]
        three = plan(*(assign(hotspot_id=h, start_min=T0 + h) for h in range(1, 4)))

        report = validate_plan(spec(), three, [sat(storage=90.0)], passes)

        assert _codes(report) == [(2, "storage_full")]
        for single in three.assignments:
            assert validate_plan(spec(), plan(single), [sat(storage=90.0)], passes).passed

    def test_storage_is_not_recovered_by_waiting(self) -> None:
        passes = [
            make_pass(hotspot_id=1, start_min=T0),
            make_pass(hotspot_id=2, start_min=FAR),
        ]
        far_apart = plan(assign(hotspot_id=1, start_min=T0), assign(hotspot_id=2, start_min=FAR))

        report = validate_plan(spec(), far_apart, [sat(storage=95.0)], passes)

        assert _codes(report) == [(1, "storage_full")]


class TestSeveralProblems:
    def test_every_problem_is_reported_with_its_assignment_index(self) -> None:
        satellites = [
            sat(1, SensorType.THERMAL),
            sat(2, SensorType.RADAR),
            sat(3, SensorType.THERMAL, status=SatelliteStatus.OFFLINE),
            sat(4, SensorType.THERMAL, battery=13.0),
            sat(5, SensorType.THERMAL, storage=100.0),
        ]
        passes = [make_pass(sat_id=s, hotspot_id=s, start_min=T0 + s) for s in (1, 2, 3, 4, 5)]
        bad = plan(
            assign(1, 1, T0 + 1),  # fine
            assign(2, 2, T0 + 2),  # radar was not asked for
            assign(3, 3, T0 + 3),  # offline
            assign(1, 9, T0 + 9),  # no pass for hotspot 9
            assign(4, 4, T0 + 4),  # battery
            assign(5, 5, T0 + 5),  # storage
        )

        report = validate_plan(spec(SensorType.THERMAL), bad, satellites, passes)

        assert _codes(report) == [
            (1, "capability_mismatch"),
            (2, "satellite_unavailable"),
            (3, "no_pass"),
            (4, "low_battery"),
            (5, "storage_full"),
        ]

    def test_one_assignment_can_have_several_issues(self) -> None:
        offline_radar = sat(1, SensorType.RADAR, status=SatelliteStatus.OFFLINE, battery=5.0)

        report = validate_plan(spec(SensorType.THERMAL), GOOD, [offline_radar], [])

        assert _codes(report) == [
            (0, "capability_mismatch"),
            (0, "satellite_unavailable"),
            (0, "no_pass"),
            (0, "low_battery"),
        ]

    def test_issues_are_ordered_by_assignment_then_by_code(self) -> None:
        report = validate_plan(
            spec(), plan(assign(1, 1), assign(1, 2, T0 + 1)), [sat(battery=5.0)], []
        )

        assert [(i.assignment_index, i.code) for i in report.issues] == [
            (0, "no_pass"),
            (0, "low_battery"),
            (1, "no_pass"),
            (1, "low_battery"),
        ]


class TestOrderAndIsolation:
    def test_resources_follow_time_order_not_list_order(self) -> None:
        # Listed late-first; time order makes the list position 0 the third capture.
        passes = [make_pass(hotspot_id=h, start_min=T0 + h * 10) for h in (1, 2, 3, 4)]
        listed = plan(*(assign(hotspot_id=h, start_min=T0 + h * 10) for h in (4, 3, 2, 1)))

        report = validate_plan(spec(), listed, [sat(battery=20.0)], passes)

        assert _codes(report) == [(0, "low_battery")]

    def test_the_input_is_not_changed(self) -> None:
        satellites = [sat(battery=20.0)]
        candidate = plan(assign())

        validate_plan(spec(), candidate, satellites, [PASS])

        assert satellites == [sat(battery=20.0)]
        assert candidate == plan(assign())

    def test_the_same_inputs_give_the_same_report(self) -> None:
        args = (spec(), plan(assign(), assign(hotspot_id=2)), [sat(battery=13.0)], [PASS])

        assert validate_plan(*args) == validate_plan(*args)
