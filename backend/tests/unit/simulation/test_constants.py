"""Unit test pinning the simulation constants to docs/contracts.md, section 1."""

from datetime import UTC, datetime

from app.simulation import constants


def test_constants_match_the_contract() -> None:
    assert (
        constants.EARTH_ROTATION_DEG_PER_MIN,
        constants.FOOTPRINT_RADIUS_DEG,
        constants.CAPTURE_BATTERY_COST_PCT,
        constants.CAPTURE_STORAGE_COST_PCT,
        constants.RECHARGE_PCT_PER_MIN,
        constants.MIN_BATTERY_PCT,
        constants.CAPTURE_COOLDOWN_MIN,
        constants.MAX_PLAN_ASSIGNMENTS,
        constants.PASS_SEARCH_STEP_MIN,
        constants.PASS_SEARCH_WINDOW_MIN,
        constants.SIM_EPOCH,
    ) == (0.25, 8, 3, 5, 0.04, 10, 30, 12, 0.5, 1440, datetime(2026, 1, 1, tzinfo=UTC))
