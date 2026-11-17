"""Tests for how the planner spike judges a model-driven run."""

from scripts.planner_spike import ToolCall, judge

REGION = [-123.5, 38.5, -120.5, 41.5]


def calls() -> list[ToolCall]:
    return [
        ToolCall("get_hotspots", {"region_bbox": REGION}, True),
        ToolCall("list_satellites", {}, True),
        ToolCall("find_passes", {"region_bbox": REGION, "window_min": 1440}, True),
    ]


def test_all_three_tools_with_the_operators_region_pass() -> None:
    assert judge(calls(), REGION) == (True, "3 calls")


def test_a_tool_never_called_fails_and_is_named() -> None:
    passed, reason = judge(calls()[:2], REGION)

    assert not passed
    assert "find_passes" in reason


def test_a_failed_call_fails_the_run() -> None:
    made = calls()
    made[1] = ToolCall("list_satellites", {}, False)

    passed, reason = judge(made, REGION)

    assert not passed
    assert "list_satellites" in reason


def test_a_region_the_model_changed_fails_the_run() -> None:
    made = calls()
    made[0] = ToolCall("get_hotspots", {"region_bbox": [0.0, 0.0, 1.0, 1.0]}, True)

    passed, reason = judge(made, REGION)

    assert not passed
    assert "get_hotspots used region" in reason


def test_a_short_run_spreads_its_scenarios_across_the_ten() -> None:
    from scripts.planner_eval import SCENARIOS
    from scripts.planner_spike import pick_scenarios

    picked = pick_scenarios(3)

    assert [SCENARIOS.index(s) for s in picked] == [0, 3, 6]
    assert len(pick_scenarios(10)) == 10
    assert len(pick_scenarios(99)) == 10
    assert len(pick_scenarios(0)) == 1
