"""Check the engine against data/fixtures/orbit_parity.json, shared with the TypeScript port."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.simulation.constants import EARTH_ROTATION_DEG_PER_MIN, SIM_EPOCH
from app.simulation.engine import SatelliteState, position
from scripts.orbit_parity import build_fixture

FIXTURE = Path(__file__).resolve().parents[4] / "data" / "fixtures" / "orbit_parity.json"
# Matches the tolerance the frontend test uses, in degrees.
TOLERANCE_DEG = 0.01


def _load() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _state(satellite: dict[str, float]) -> SatelliteState:
    return SatelliteState(
        inclination_deg=satellite["inclination_deg"],
        raan_deg=satellite["raan_deg"],
        period_min=satellite["period_min"],
        phase_rad=satellite["phase_rad"],
    )


def test_fixture_constants_equal_the_backend_constants() -> None:
    constants = _load()["constants"]

    assert constants["earth_rotation_deg_per_min"] == EARTH_ROTATION_DEG_PER_MIN
    assert datetime.fromisoformat(constants["sim_epoch"]) == SIM_EPOCH
    assert SIM_EPOCH.tzinfo is UTC


def test_engine_matches_every_fixture_entry() -> None:
    fixture = _load()
    states = {s["id"]: _state(s) for s in fixture["satellites"]}

    for entry in fixture["entries"]:
        for expected in entry["positions"]:
            actual = position(states[expected["id"]], entry["t_min"])
            assert actual.lat_deg == pytest.approx(expected["lat_deg"], abs=TOLERANCE_DEG)
            assert actual.lon_deg == pytest.approx(expected["lon_deg"], abs=TOLERANCE_DEG)


def test_fixture_has_twenty_times_for_four_satellites() -> None:
    fixture = _load()

    assert len(fixture["entries"]) == 20
    assert all(len(entry["positions"]) == 4 for entry in fixture["entries"])


def test_fixture_includes_longitudes_next_to_the_wrap() -> None:
    longitudes = [p["lon_deg"] for e in _load()["entries"] for p in e["positions"]]

    assert any(lon < -150 for lon in longitudes)
    assert any(lon > 150 for lon in longitudes)
    assert all(-180 <= lon < 180 for lon in longitudes)


def test_committed_fixture_is_up_to_date() -> None:
    fixture = _load()
    rebuilt = build_fixture(fixture["satellites"])

    assert rebuilt["constants"] == fixture["constants"]
    assert [e["t_min"] for e in rebuilt["entries"]] == [e["t_min"] for e in fixture["entries"]]
    # Platforms differ in the last float digit, so compare positions with a tight tolerance.
    for new_entry, old_entry in zip(rebuilt["entries"], fixture["entries"], strict=True):
        for new_pos, old_pos in zip(new_entry["positions"], old_entry["positions"], strict=True):
            assert new_pos["id"] == old_pos["id"]
            assert new_pos["lat_deg"] == pytest.approx(old_pos["lat_deg"], abs=1e-9)
            assert new_pos["lon_deg"] == pytest.approx(old_pos["lon_deg"], abs=1e-9)
