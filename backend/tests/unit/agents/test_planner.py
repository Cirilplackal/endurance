"""Tests for the planner: candidate passes, the model's plan, the retry and the greedy fallback."""

import json
from typing import Any

import httpx
import pytest

from app.agents.facts import Facts
from app.agents.planner import (
    MAX_CANDIDATE_PASSES,
    PlannerReply,
    candidate_passes,
    plan_mission,
    render_prompt,
    reply_problems,
)
from app.agents.safety import validate_plan
from app.orchestration.errors import MissionFailedError
from app.schemas.hotspot import HotspotRead
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteStatus
from app.simulation.constants import MAX_PLAN_ASSIGNMENTS
from app.simulation.pass_finder import Pass
from tests.factories import FakeProvider
from tests.unit.agents.helpers import T0, hotspot, make_pass, sat, spec

THERMAL = SensorType.THERMAL
OPTICAL = SensorType.OPTICAL


def reply(*picks: tuple[int, str], summary: str = "Two looks at the strongest fire.") -> str:
    """A planner reply as the model would write it."""
    return json.dumps(
        {
            "picks": [{"pass_number": n, "reason": reason} for n, reason in picks],
            "summary": summary,
        }
    )


def facts(
    passes: list[Pass] | None = None,
    hotspots: list[HotspotRead] | None = None,
    **kwargs: Any,
) -> Facts:
    """Facts for a thermal and an optical satellite over three fires."""
    spots = (
        hotspots
        if hotspots is not None
        else [hotspot(1, 390.0), hotspot(2, 360.0), hotspot(3, 340.0)]
    )
    found = (
        passes
        if passes is not None
        else [
            make_pass(1, 1, T0 + 10, "thermal"),
            make_pass(2, 1, T0 + 30, "optical"),
            make_pass(1, 2, T0 + 50, "thermal"),
            make_pass(2, 3, T0 + 70, "optical"),
        ]
    )
    return Facts(
        sim_time_min=kwargs.pop("sim_time_min", T0),
        satellites=kwargs.pop("satellites", [sat(1, THERMAL), sat(2, OPTICAL)]),
        passes=found,
        hotspots=spots,
    )


class TestCandidatePasses:
    def test_only_available_satellites_with_a_required_sensor_count(self) -> None:
        satellites = [
            sat(1, THERMAL),
            sat(2, OPTICAL),
            sat(3, THERMAL, SatelliteStatus.OFFLINE),
            sat(4, THERMAL, SatelliteStatus.TASKED),
            sat(5, SensorType.RADAR),
        ]
        passes = [make_pass(i, 1, T0 + i, s.sensor_type.value) for i, s in enumerate(satellites, 1)]

        result = candidate_passes(spec(THERMAL), facts(passes, satellites=satellites))

        assert [p.satellite_id for p in result] == [1]

    def test_only_the_earliest_pass_of_a_satellite_over_a_hotspot_is_kept(self) -> None:
        passes = [make_pass(1, 1, T0 + 90), make_pass(1, 1, T0 + 20), make_pass(1, 1, T0 + 60)]

        result = candidate_passes(spec(THERMAL), facts(passes))

        assert [p.start_min for p in result] == [T0 + 20]

    def test_the_strongest_fires_come_first_then_the_earliest_pass(self) -> None:
        hotspots = [hotspot(1, 340.0), hotspot(2, 390.0), hotspot(3, 365.0)]
        passes = [make_pass(1, h.id, T0 + 10 * (4 - h.id)) for h in hotspots]

        result = candidate_passes(spec(THERMAL), facts(passes, hotspots))

        assert [p.hotspot_id for p in result] == [2, 3, 1]

    def test_the_list_is_cut_to_the_maximum_length(self) -> None:
        hotspots = [hotspot(i, 400.0 - i) for i in range(1, 50)]
        passes = [make_pass(1, h.id, T0 + h.id) for h in hotspots]

        result = candidate_passes(spec(THERMAL), facts(passes, hotspots))

        assert len(result) == MAX_CANDIDATE_PASSES == 30
        assert [p.hotspot_id for p in result] == list(range(1, 31))

    def test_no_pass_gives_an_empty_list(self) -> None:
        assert candidate_passes(spec(THERMAL), facts([], [hotspot()])) == []


class TestPrompt:
    def test_passes_are_numbered_from_one_with_the_facts_the_model_needs(self) -> None:
        candidates = candidate_passes(spec(THERMAL, OPTICAL), facts())

        text = render_prompt(spec(THERMAL, OPTICAL), candidates, facts())

        assert "Required sensors: thermal, optical" in text
        assert f"Choose at most {MAX_PLAN_ASSIGNMENTS} passes." in text
        assert "1. satellite 1 (thermal) over hotspot 1 (390 K, 80% confidence)" in text
        assert "starts in 10 min" in text
        assert len(text.splitlines()) == 4 + len(candidates)

    def test_a_pass_already_under_way_starts_in_zero_minutes(self) -> None:
        text = render_prompt(
            spec(THERMAL), [make_pass(1, 1, T0 - 5)], facts([make_pass(1, 1, T0 - 5)])
        )

        assert "starts in 0 min" in text


class TestReplyProblems:
    def candidates(self) -> list[Pass]:
        return candidate_passes(spec(THERMAL, OPTICAL), facts())

    def test_a_good_reply_has_no_problem(self) -> None:
        parsed = PlannerReply.model_validate_json(reply((1, "A."), (2, "B.")))

        assert reply_problems(parsed, self.candidates()) == []

    @pytest.mark.parametrize("number", [0, 5, -1])
    def test_a_number_outside_the_list_is_named(self, number: int) -> None:
        parsed = PlannerReply.model_validate_json(reply((number, "A.")))

        (problem,) = reply_problems(parsed, self.candidates())

        assert f"{number}" in problem
        assert "not in the list" in problem

    def test_a_number_chosen_twice_is_named(self) -> None:
        parsed = PlannerReply.model_validate_json(reply((1, "A."), (1, "B.")))

        (problem,) = reply_problems(parsed, self.candidates())

        assert "1 were chosen twice" in problem

    def test_too_many_picks_is_a_problem(self) -> None:
        picks = [(1, "A.")] * (MAX_PLAN_ASSIGNMENTS + 1)
        parsed = PlannerReply.model_validate_json(reply(*picks))

        assert any("at most 12" in p for p in reply_problems(parsed, self.candidates()))

    def test_the_reply_schema_has_no_place_for_an_id_or_a_time(self) -> None:
        fields = set(PlannerReply.model_fields) | {"pass_number", "reason"}

        assert fields == {"picks", "summary", "pass_number", "reason"}


class TestModelPlan:
    async def test_a_valid_reply_becomes_a_plan_labelled_llm(self) -> None:
        provider = FakeProvider(reply((2, "Optical on the strongest fire."), (1, "Thermal first.")))
        mission = spec(THERMAL, OPTICAL)

        outcome = await plan_mission(provider, mission, facts())

        assert outcome.plan.planner == "llm"
        assert outcome.fallback_reason is None
        assert outcome.attempts == 1
        assert len(provider.calls) == 1
        # Time order, whatever order the model listed them in.
        assert [(a.satellite_id, a.hotspot_id, a.start_min) for a in outcome.plan.assignments] == [
            (1, 1, T0 + 10),
            (2, 1, T0 + 30),
        ]
        assert [a.reason for a in outcome.plan.assignments] == [
            "Thermal first.",
            "Optical on the strongest fire.",
        ]
        assert outcome.plan.summary == "Two looks at the strongest fire."

    async def test_the_ids_and_times_come_from_the_pass_not_from_the_model(self) -> None:
        # The reply names only a number; whatever the model might have thought, the
        # assignment carries the pass's own satellite, hotspot and start.
        provider = FakeProvider(reply((3, "Weaker fire.")))

        outcome = await plan_mission(provider, spec(THERMAL, OPTICAL), facts())

        (assignment,) = outcome.plan.assignments
        assert (assignment.satellite_id, assignment.hotspot_id) == (1, 2)
        assert assignment.start_min == T0 + 50

    async def test_a_plan_the_model_made_has_passed_the_safety_check(self) -> None:
        mission = spec(THERMAL, OPTICAL)
        scenario = facts()
        outcome = await plan_mission(FakeProvider(reply((1, "A."), (2, "B."))), mission, scenario)

        again = validate_plan(mission, outcome.plan, scenario.satellites, scenario.passes)

        assert outcome.report.passed and again.passed


class TestRetryAndFallback:
    async def test_a_reply_that_is_not_json_gets_exactly_one_retry(self) -> None:
        provider = FakeProvider("not json", reply((1, "A.")))

        outcome = await plan_mission(provider, spec(THERMAL, OPTICAL), facts())

        assert outcome.plan.planner == "llm"
        assert outcome.attempts == 2
        assert len(provider.calls) == 2
        assert "Your previous reply was rejected" in provider.calls[1][1]

    async def test_the_retry_names_an_unknown_pass_number(self) -> None:
        provider = FakeProvider(reply((9, "A.")), reply((1, "A.")))

        outcome = await plan_mission(provider, spec(THERMAL, OPTICAL), facts())

        assert outcome.plan.planner == "llm"
        assert "pass number(s) 9 are not in the list" in provider.calls[1][1]

    async def test_a_second_bad_reply_gives_the_greedy_plan_and_no_third_call(self) -> None:
        provider = FakeProvider("not json", reply((9, "A.")))

        outcome = await plan_mission(provider, spec(THERMAL, OPTICAL), facts())

        assert outcome.plan.planner == "greedy_fallback"
        assert outcome.attempts == 2
        assert len(provider.calls) == 2
        assert outcome.fallback_reason is not None
        assert "not in the list" in outcome.fallback_reason
        assert outcome.plan.assignments

    async def test_a_plan_that_fails_the_safety_check_is_sent_back_with_the_issue(self) -> None:
        # Satellite 1 has 11 percent battery, so any capture would take it to 8 percent.
        satellites = [sat(1, THERMAL, battery=11.0), sat(2, THERMAL)]
        passes = [make_pass(1, 1, T0 + 10), make_pass(2, 1, T0 + 40)]
        provider = FakeProvider(reply((1, "First.")), reply((2, "Second.")))

        outcome = await plan_mission(provider, spec(THERMAL), facts(passes, satellites=satellites))

        assert outcome.plan.planner == "llm"
        assert "pass 1: Battery would fall to 8.0%" in provider.calls[1][1]
        assert [a.satellite_id for a in outcome.plan.assignments] == [2]

    async def test_a_plan_that_keeps_failing_safety_is_replaced_by_a_safe_greedy_plan(self) -> None:
        satellites = [sat(1, THERMAL, battery=11.0), sat(2, THERMAL)]
        passes = [make_pass(1, 1, T0 + 10), make_pass(2, 1, T0 + 40)]
        provider = FakeProvider(reply((1, "First.")), reply((1, "First again.")))
        scenario = facts(passes, satellites=satellites)

        outcome = await plan_mission(provider, spec(THERMAL), scenario)

        assert outcome.plan.planner == "greedy_fallback"
        assert validate_plan(spec(THERMAL), outcome.plan, satellites, passes).passed

    async def test_an_unreachable_model_goes_straight_to_the_greedy_plan(self) -> None:
        provider = FakeProvider(httpx.ConnectError("Ollama is not running"))

        outcome = await plan_mission(provider, spec(THERMAL, OPTICAL), facts())

        assert outcome.plan.planner == "greedy_fallback"
        assert outcome.attempts == 0
        assert len(provider.calls) == 1
        assert outcome.fallback_reason is not None
        assert "could not be reached" in outcome.fallback_reason

    async def test_the_plan_is_truthfully_labelled_in_every_case(self) -> None:
        cases: list[tuple[list[str | Exception], str]] = [
            ([reply((1, "A."))], "llm"),
            (["bad", reply((1, "A."))], "llm"),
            (["bad", "bad"], "greedy_fallback"),
            ([RuntimeError("down")], "greedy_fallback"),
        ]
        for replies, expected in cases:
            outcome = await plan_mission(FakeProvider(*replies), spec(THERMAL, OPTICAL), facts())

            assert outcome.plan.planner == expected


class TestNoPlan:
    async def test_without_a_candidate_pass_the_mission_fails_saying_so(self) -> None:
        provider = FakeProvider()

        with pytest.raises(MissionFailedError, match="has a pass over a hotspot"):
            await plan_mission(provider, spec(THERMAL), facts([], [hotspot()]))

        assert provider.calls == []

    async def test_passes_of_a_sensor_nobody_asked_for_are_not_candidates(self) -> None:
        passes = [make_pass(2, 1, T0 + 5, "optical")]

        with pytest.raises(MissionFailedError):
            await plan_mission(FakeProvider(), spec(THERMAL), facts(passes))

    async def test_when_every_candidate_breaks_a_rule_the_mission_fails_with_a_reason(self) -> None:
        # The only satellite has too little battery for any capture.
        scenario = facts([make_pass(1, 1, T0 + 10)], satellites=[sat(1, THERMAL, battery=10.0)])
        provider = FakeProvider(reply((1, "A.")), reply((1, "A.")))

        with pytest.raises(MissionFailedError, match="No safe plan exists"):
            await plan_mission(provider, spec(THERMAL), scenario)
