"""Tests for the report step: the facts, the confidence formula, the narrative and its fallback."""

from typing import Any

from app.agents.report import (
    ReportRecords,
    build_report_facts,
    combine_confidence,
    numbers_in,
    percent,
    render_facts,
    result_line,
    template_narrative,
    unsupported_numbers,
    write_narrative,
    write_report,
)
from app.llm.provider import LLMOutputError
from app.schemas.hotspot import HotspotSource
from app.schemas.mission import SensorType
from app.schemas.observation import ObservationRead
from app.schemas.report import MissionReport, ReportFacts
from tests.factories import FakeProvider
from tests.unit.agents.helpers import NOW, assign, hotspot, plan

THERMAL, OPTICAL = SensorType.THERMAL, SensorType.OPTICAL
SENSORS = {1: THERMAL, 2: OPTICAL}


def capture(
    obs_id: int,
    hotspot_id: int = 1,
    satellite_id: int = 1,
    callsign: str = "PGS-03",
    sensor: SensorType = THERMAL,
    confidence: float = 0.4,
    at_min: float = 1000.0,
) -> ObservationRead:
    """A stored capture."""
    return ObservationRead(
        id=obs_id,
        mission_id=1,
        satellite_id=satellite_id,
        callsign=callsign,
        sensor_type=sensor,
        hotspot_id=hotspot_id,
        hotspot_lat=5.0,
        hotspot_lon=5.0,
        captured_at_min=at_min,
        footprint_lat=5.0,
        footprint_lon=5.0,
        reading={"brightness_k": 350.0},
        confidence=confidence,
        data_size_mb=40.0,
        created_at=NOW,
    )


def records(*captures: ObservationRead) -> ReportRecords:
    return ReportRecords(observations=captures, callsigns={1: "PGS-03", 2: "ORN-01"})


# Two planned captures of hotspot 1 (detection 0.5): one stored, one skipped; hotspot 2 untouched.
PLAN = plan(assign(1, 1, 1000.0), assign(2, 1, 1010.0), assign(2, 2, 1020.0))
EXECUTION: dict[str, Any] = {
    "captured": [{"satellite_id": 1, "hotspot_id": 1, "start_min": 1000.0, "observation_id": 7}],
    "skipped": [
        {"satellite_id": 2, "hotspot_id": 1, "start_min": 1010.0, "reason": "ORN-01 is offline."},
        {"satellite_id": 2, "hotspot_id": 2, "start_min": 1020.0, "reason": "ORN-01 is offline."},
    ],
}
HOTSPOTS = [hotspot(1, confidence=0.5), hotspot(2, confidence=0.2)]


def facts_for_tests() -> ReportFacts:
    return build_report_facts(
        PLAN, EXECUTION, records(capture(7, confidence=0.4)), HOTSPOTS, SENSORS
    )


class TestConfidenceFormula:
    def test_without_a_capture_it_is_the_detection_confidence(self) -> None:
        assert combine_confidence(0.55, []) == 0.55

    def test_one_capture_combines_as_independent_evidence(self) -> None:
        # 1 - (1 - 0.55) * (1 - 0.386) = 1 - 0.45 * 0.614 = 0.7237, rounded to 3 decimals.
        assert combine_confidence(0.55, [0.386]) == 0.724

    def test_several_captures_multiply_their_chances_of_being_wrong(self) -> None:
        # 1 - 0.5 * 0.6 * 0.6 = 0.82
        assert combine_confidence(0.5, [0.4, 0.4]) == 0.82

    def test_the_same_inputs_always_give_the_same_result(self) -> None:
        assert {combine_confidence(0.3, [0.2, 0.7]) for _ in range(50)} == {0.832}

    def test_the_order_of_the_captures_does_not_matter(self) -> None:
        assert combine_confidence(0.3, [0.2, 0.7, 0.5]) == combine_confidence(0.3, [0.5, 0.2, 0.7])

    def test_a_capture_never_lowers_the_confidence(self) -> None:
        assert combine_confidence(0.6, [0.0]) == 0.6
        assert combine_confidence(0.6, [0.1]) >= 0.6

    def test_a_certain_source_makes_it_certain(self) -> None:
        assert combine_confidence(1.0, [0.2]) == 1.0
        assert combine_confidence(0.2, [1.0]) == 1.0

    def test_it_stays_between_zero_and_one_and_clamps_bad_inputs(self) -> None:
        assert combine_confidence(0.0, []) == 0.0
        assert combine_confidence(-0.5, [1.7]) == 1.0
        assert combine_confidence(1.5, []) == 1.0

    def test_percent_is_a_whole_number(self) -> None:
        assert [percent(0.724), percent(0.005), percent(1.0)] == [72, 0, 100]


class TestFacts:
    def test_the_counts_come_from_the_plan_the_stored_captures_and_the_skips(self) -> None:
        facts = facts_for_tests()

        assert (facts.planned, facts.captured, facts.skipped_count) == (3, 1, 2)
        assert result_line(facts) == "1 of 3 planned captures stored; 2 skipped."

    def test_each_planned_hotspot_appears_once_in_plan_order_with_its_confidence(self) -> None:
        facts = facts_for_tests()

        assert [t.hotspot_id for t in facts.targets] == [1, 2]
        first, second = facts.targets
        assert (first.captures, first.sensors, first.confidence) == (1, [THERMAL], 0.7)
        # A hotspot with no stored capture keeps its detection confidence.
        assert (second.captures, second.sensors, second.confidence) == (0, [], 0.2)

    def test_each_satellite_the_plan_used_is_counted(self) -> None:
        facts = facts_for_tests()

        assert [(s.callsign, s.sensor_type, s.captures, s.skipped) for s in facts.satellites] == [
            ("PGS-03", THERMAL, 1, 0),
            ("ORN-01", OPTICAL, 0, 2),
        ]

    def test_every_stored_capture_is_listed(self) -> None:
        facts = facts_for_tests()

        assert [(c.observation_id, c.hotspot_id, c.callsign) for c in facts.captures] == [
            (7, 1, "PGS-03")
        ]

    def test_skipped_captures_are_listed_with_their_reason(self) -> None:
        facts = facts_for_tests()

        assert [(k.callsign, k.hotspot_id, k.reason) for k in facts.skipped] == [
            ("ORN-01", 1, "ORN-01 is offline."),
            ("ORN-01", 2, "ORN-01 is offline."),
        ]

    def test_the_tool_error_prefix_is_dropped_from_a_skip_reason(self) -> None:
        execution = {
            "captured": [],
            "skipped": [
                {
                    "satellite_id": 1,
                    "hotspot_id": 1,
                    "start_min": 1.0,
                    "reason": "Error executing tool simulate_observation: wait for the cooldown.",
                }
            ],
        }

        facts = build_report_facts(plan(assign(1, 1)), execution, records(), HOTSPOTS, SENSORS)

        assert facts.skipped[0].reason == "wait for the cooldown."

    def test_a_mission_with_no_skips_has_an_empty_list(self) -> None:
        facts = build_report_facts(
            plan(assign(1, 1)),
            {"captured": [], "skipped": []},
            records(capture(7)),
            HOTSPOTS,
            SENSORS,
        )

        assert facts.skipped == [] and facts.skipped_count == 0

    def test_a_satellite_without_a_callsign_is_named_by_its_id(self) -> None:
        facts = build_report_facts(
            plan(assign(9, 1)),
            {"captured": [], "skipped": []},
            ReportRecords(observations=[], callsigns={}),
            HOTSPOTS,
            {9: THERMAL},
        )

        assert facts.satellites[0].callsign == "SAT 9"

    def test_the_item_with_no_hotspot_record_is_left_out_not_invented(self) -> None:
        facts = build_report_facts(
            plan(assign(1, 99)), {"captured": [], "skipped": []}, records(), HOTSPOTS, SENSORS
        )

        assert facts.targets == []


class TestProvenance:
    def test_captures_satellites_and_skips_are_simulated(self) -> None:
        facts = facts_for_tests()

        labels = {c.provenance for c in facts.captures}
        labels |= {s.provenance for s in facts.satellites} | {k.provenance for k in facts.skipped}
        assert labels == {"simulated"}

    def test_a_synthetic_hotspot_is_simulated_with_its_source_and_retrieval_time(self) -> None:
        target = facts_for_tests().targets[0]

        assert (target.provenance, target.source) == ("simulated", "synthetic")
        assert target.retrieved_at == NOW.isoformat()

    def test_a_firms_hotspot_is_real_until_a_simulated_capture_joins_its_confidence(self) -> None:
        real = hotspot(1, confidence=0.5).model_copy(update={"source": HotspotSource.FIRMS})
        unobserved = build_report_facts(
            plan(assign(1, 1)), {"captured": [], "skipped": []}, records(), [real], SENSORS
        ).targets[0]
        observed = build_report_facts(
            plan(assign(1, 1)),
            {"captured": [], "skipped": []},
            records(capture(7)),
            [real],
            SENSORS,
        ).targets[0]

        assert (unobserved.provenance, unobserved.confidence_provenance) == ("real", "real")
        assert (observed.provenance, observed.confidence_provenance) == ("real", "simulated")


class TestNumbers:
    def test_numbers_are_compared_as_values(self) -> None:
        assert numbers_in("at 42.40 and 3, id 03") == {42.4, 3.0}

    def test_numbers_the_facts_lack_are_reported(self) -> None:
        assert unsupported_numbers("Hotspot 1 at 70% and 99%", "Hotspot 1 at 70%") == [99.0]

    def test_the_rendered_facts_hold_every_figure_a_narrative_may_use(self) -> None:
        text = render_facts(facts_for_tests())

        assert numbers_in(text) >= {1.0, 3.0, 2.0, 70.0, 50.0, 20.0}
        assert "ORN-01 on hotspot 1: ORN-01 is offline." in text


GOOD = (
    '{"summary": "1 of 3 planned captures stored; 2 skipped.",'
    ' "follow_ups": ["Observe hotspot 2 again."]}'
)
INVENTED = '{"summary": "Stored 1 of 3 captures, 85% sure.", "follow_ups": []}'


class TestNarrative:
    async def test_a_valid_reply_is_the_narrative_tagged_as_the_models(self) -> None:
        provider = FakeProvider(GOOD)

        narrative = await write_narrative(provider, facts_for_tests())

        assert narrative.source == "llm"
        assert narrative.model == "fake:model"
        assert narrative.fallback_reason is None
        assert narrative.follow_ups == ["Observe hotspot 2 again."]

    async def test_the_model_is_given_the_facts_and_only_the_facts(self) -> None:
        provider = FakeProvider(GOOD)

        await write_narrative(provider, facts_for_tests())

        assert render_facts(facts_for_tests()) in provider.calls[0][1]

    async def test_a_number_that_is_not_in_the_facts_is_rejected_and_the_model_tries_again(
        self,
    ) -> None:
        provider = FakeProvider(INVENTED, GOOD)

        narrative = await write_narrative(provider, facts_for_tests())

        assert narrative.source == "llm"
        assert "85" in provider.calls[1][1]
        assert "not in the facts" in provider.calls[1][1]

    async def test_two_replies_with_invented_numbers_give_the_template_and_say_why(self) -> None:
        provider = FakeProvider(INVENTED, INVENTED)

        narrative = await write_narrative(provider, facts_for_tests())

        assert narrative.source == "template"
        assert narrative.model is None
        assert narrative.fallback_reason is not None
        assert "85" in narrative.fallback_reason

    async def test_a_reply_that_is_not_valid_json_for_the_schema_is_retried_then_templated(
        self,
    ) -> None:
        provider = FakeProvider("not json", '{"summary": ""}')

        narrative = await write_narrative(provider, facts_for_tests())

        assert narrative.source == "template"
        assert len(provider.calls) == 2

    async def test_a_model_that_cannot_be_reached_gives_the_template_with_the_reason(self) -> None:
        provider = FakeProvider(ConnectionError("connection refused"))

        narrative = await write_narrative(provider, facts_for_tests())

        assert narrative.source == "template"
        assert narrative.fallback_reason is not None
        assert "could not be reached" in narrative.fallback_reason
        assert "connection refused" in narrative.fallback_reason
        assert len(provider.calls) == 1

    async def test_an_output_error_then_a_good_reply_still_succeeds(self) -> None:
        provider = FakeProvider(LLMOutputError("bad", "x"), GOOD)

        assert (await write_narrative(provider, facts_for_tests())).source == "llm"


class TestTemplate:
    def test_it_states_the_result_and_the_most_certain_target(self) -> None:
        narrative = template_narrative(facts_for_tests(), "why")

        assert narrative.summary == (
            "1 of 3 planned captures stored; 2 skipped. "
            "The most certain target is hotspot 1 at 70%."
        )

    def test_it_suggests_replanning_skips_and_observing_low_confidence_targets_again(self) -> None:
        narrative = template_narrative(facts_for_tests(), "why")

        assert narrative.follow_ups == [
            "Re-plan the 2 skipped captures once the reasons listed have cleared.",
            "Observe hotspot 2 again: its confidence is 20%.",
        ]

    def test_it_is_labelled_as_a_template_with_its_reason(self) -> None:
        narrative = template_narrative(facts_for_tests(), "The model was down.")

        assert (narrative.source, narrative.fallback_reason) == ("template", "The model was down.")

    def test_it_contains_only_numbers_from_the_facts(self) -> None:
        facts = facts_for_tests()
        narrative = template_narrative(facts, "why")

        text = " ".join([narrative.summary, *narrative.follow_ups])
        assert unsupported_numbers(text, render_facts(facts)) == []

    def test_follow_ups_are_capped(self) -> None:
        many = plan(*(assign(1, i) for i in range(1, 9)))
        facts = build_report_facts(
            many,
            {"captured": [], "skipped": []},
            records(),
            [hotspot(i, confidence=0.1) for i in range(1, 9)],
            SENSORS,
        )

        assert len(template_narrative(facts, "why").follow_ups) == 3


class TestWholeReport:
    async def test_the_report_repeats_the_narrative_summary_and_the_counts_at_the_top(self) -> None:
        report = await write_report(
            FakeProvider(GOOD), PLAN, EXECUTION, records(capture(7)), HOTSPOTS, SENSORS
        )

        assert isinstance(report, MissionReport)
        assert report.summary == report.narrative.summary
        assert (report.observations, report.skipped) == (1, 2)
        assert report.observations == report.facts.captured

    async def test_every_number_in_the_stored_narrative_is_in_the_facts(self) -> None:
        for reply in (GOOD, INVENTED, INVENTED):
            report = await write_report(
                FakeProvider(*([reply] * 2)),
                PLAN,
                EXECUTION,
                records(capture(7)),
                HOTSPOTS,
                SENSORS,
            )
            text = " ".join([report.narrative.summary, *report.narrative.follow_ups])

            assert unsupported_numbers(text, render_facts(report.facts)) == []

    async def test_the_report_is_plain_json_for_storage(self) -> None:
        report = await write_report(
            FakeProvider(GOOD), PLAN, EXECUTION, records(capture(7)), HOTSPOTS, SENSORS
        )

        restored = MissionReport.model_validate(report.model_dump(mode="json"))

        assert restored == report


async def test_the_model_is_called_at_most_twice() -> None:
    provider = FakeProvider(INVENTED, INVENTED)

    await write_narrative(provider, facts_for_tests())

    assert len(provider.calls) == 2
