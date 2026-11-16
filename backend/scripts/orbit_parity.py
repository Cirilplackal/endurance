"""Write data/fixtures/orbit_parity.json: backend orbit positions the TypeScript port must match.

Regenerate with `uv run python -m scripts.orbit_parity` from `backend/`.
"""

import json
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.simulation.constants import EARTH_ROTATION_DEG_PER_MIN, SIM_EPOCH
from app.simulation.engine import SatelliteState, position
from scripts.seed import load_profiles

FIXTURE_FILE = Path("fixtures") / "orbit_parity.json"

# Spread over about two days of sim time, in minutes.
_FIXED_TIMES_MIN = (
    0.0, 1.0, 7.5, 23.25, 47.0, 95.0, 128.4, 240.0, 333.3, 480.0,
    612.75, 720.0, 901.1, 1100.0, 1440.0, 2000.5,
)  # fmt: skip
# Search step and window for the longitude wrap, in minutes.
_WRAP_STEP_MIN = 0.25
_WRAP_WINDOW_MIN = 1440.0


def _state(profile_json: dict[str, float]) -> SatelliteState:
    """Build the engine state for one satellite's orbital elements."""
    return SatelliteState(
        inclination_deg=profile_json["inclination_deg"],
        raan_deg=profile_json["raan_deg"],
        period_min=profile_json["period_min"],
        phase_rad=profile_json["phase_rad"],
    )


def wrap_times_min(satellite: dict[str, float]) -> list[float]:
    """Return the first sim time after the ground track crosses ±180° longitude, in minutes."""
    state = _state(satellite)
    previous = position(state, 0.0).lon_deg
    steps = int(_WRAP_WINDOW_MIN / _WRAP_STEP_MIN)
    for step in range(1, steps + 1):
        t_min = step * _WRAP_STEP_MIN
        current = position(state, t_min).lon_deg
        # A jump of more than half a turn can only be the wrap, not real motion.
        if abs(current - previous) > 180.0:
            return [t_min]
        previous = current
    return []


def build_fixture(satellites: list[dict[str, float]]) -> dict[str, Any]:
    """Compute the fixture: constants, orbital elements and positions at 20 sim times."""
    times = list(_FIXED_TIMES_MIN)
    for satellite in satellites:
        times.extend(wrap_times_min(satellite))
    entries = []
    for t_min in sorted(set(times)):
        positions = []
        for satellite in satellites:
            point = position(_state(satellite), t_min)
            positions.append(
                {"id": satellite["id"], "lat_deg": point.lat_deg, "lon_deg": point.lon_deg}
            )
        entries.append({"t_min": t_min, "positions": positions})
    return {
        "constants": {
            "earth_rotation_deg_per_min": EARTH_ROTATION_DEG_PER_MIN,
            "sim_epoch": SIM_EPOCH.isoformat().replace("+00:00", "Z"),
        },
        "satellites": satellites,
        "entries": entries,
    }


def main() -> None:
    """Write the fixture under the configured data folder."""
    data_dir = get_settings().data_dir
    profiles = load_profiles(data_dir)
    keys = ("id", "inclination_deg", "raan_deg", "period_min", "phase_rad")
    satellites = [{key: getattr(profile, key) for key in keys} for profile in profiles]
    fixture = build_fixture(satellites)
    target = data_dir / FIXTURE_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {target}.")


if __name__ == "__main__":
    main()
