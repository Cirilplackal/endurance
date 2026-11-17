"""Tests for the planner evaluation script, with a fake model and the repository's seed data."""

import json
from pathlib import Path

from app.core.config import get_settings
from scripts.planner_eval import (
    SCENARIOS,
    EvalResult,
    build_facts,
    format_report,
    region_of,
    run_eval,
)
from tests.factories import FakeClock, FakeProvider

DATA_DIR = get_settings().data_dir
CAPABILITIES = '{"required_capabilities": ["thermal", "optical", "radar", "weather"]}'
FIRST_PASS = json.dumps({"picks": [{"pass_number": 1, "reason": "Best."}], "summary": "One."})


def test_there_are_ten_scenarios_each_with_a_valid_region() -> None:
    assert len(SCENARIOS) == 10
    for scenario in SCENARIOS:
        west, south, east, north = region_of(scenario)
        assert south < north and west < east


def test_the_facts_for_a_region_have_the_fleet_hotspots_and_passes() -> None:
    facts = build_facts(DATA_DIR, region_of(SCENARIOS[0]))

    assert [s.id for s in facts.satellites] == [1, 2, 3, 4]
    assert facts.hotspots
    assert facts.passes
    assert {h.source.value for h in facts.hotspots} == {"synthetic"}


def test_the_facts_are_the_same_every_time() -> None:
    region = region_of(SCENARIOS[0])

    assert build_facts(DATA_DIR, region) == build_facts(DATA_DIR, region)


async def test_a_model_that_answers_well_plans_every_objective() -> None:
    replies = [r for _ in SCENARIOS[:3] for r in (CAPABILITIES, FIRST_PASS)]

    results = await run_eval(FakeProvider(*replies), DATA_DIR, SCENARIOS[:3], FakeClock(2.0))

    assert [r.planner for r in results] == ["llm"] * 3
    assert all(r.valid for r in results)
    assert all(r.latency_s == 2.0 for r in results)


async def test_a_model_that_answers_badly_gives_valid_greedy_plans() -> None:
    replies = [r for _ in SCENARIOS[:2] for r in (CAPABILITIES, "bad", "bad")]

    results = await run_eval(FakeProvider(*replies), DATA_DIR, SCENARIOS[:2], FakeClock(1.0))

    assert [r.planner for r in results] == ["greedy_fallback"] * 2
    assert all(r.valid for r in results)


async def test_an_objective_the_commander_cannot_read_is_reported_as_failed() -> None:
    results = await run_eval(FakeProvider("bad", "bad"), DATA_DIR, SCENARIOS[:1], FakeClock(1.0))

    assert [(r.planner, r.valid) for r in results] == [("failed", False)]


def test_the_report_gives_the_rates_and_the_average_latency() -> None:
    results = [
        EvalResult("a", "llm", True, 2.0, "1 assignments"),
        EvalResult("b", "greedy_fallback", True, 4.0, "fell back"),
        EvalResult("c", "failed", False, 6.0, "no pass"),
        EvalResult("d", "llm", True, 4.0, "1 assignments"),
    ]

    report = format_report(results)

    assert "Valid plans: 3/4. Planned by the LLM: 2/4. Greedy fallback: 1/4." in report
    assert "Average latency 4.0 s." in report


def test_an_empty_report_does_not_divide_by_zero() -> None:
    assert "0/0" in format_report([])


def test_the_script_is_listed_in_the_agent_instructions() -> None:
    agents = Path(__file__).resolve().parents[4] / "AGENTS.md"

    assert "scripts.planner_eval" in agents.read_text(encoding="utf-8")
