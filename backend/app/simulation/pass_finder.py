"""Pass finder: when does each satellite have each target inside its sensor footprint.

Pure functions: no database, network or clock. Sim time steps forward from `start_min`, and
consecutive in-footprint steps are merged into one pass. Positions and distances come from
the engine, so the finder cannot disagree with `in_footprint`.
"""

from dataclasses import dataclass

from app.simulation.constants import PASS_SEARCH_STEP_MIN, PASS_SEARCH_WINDOW_MIN
from app.simulation.engine import GroundPoint, SatelliteState, angular_distance_deg, position


@dataclass(frozen=True)
class PassSatellite:
    """A satellite to search with: its identity, sensor and orbit."""

    id: int
    sensor_type: str
    state: SatelliteState


@dataclass(frozen=True)
class PassTarget:
    """A ground target (a hotspot): latitude and longitude in degrees."""

    id: int
    lat_deg: float
    lon_deg: float


@dataclass(frozen=True)
class Pass:
    """One continuous period during which a target is inside a satellite's footprint."""

    satellite_id: int
    hotspot_id: int
    sensor_type: str
    # First and last sampled sim times (minutes) inside the footprint. A pass already under way
    # at the window start begins at `start_min`; one cut off by the window ends at its last step.
    start_min: float
    end_min: float
    # Smallest sampled great-circle distance to the target during the pass, in degrees.
    min_distance_deg: float


def find_passes(
    satellites: list[PassSatellite],
    targets: list[PassTarget],
    start_min: float,
    window_min: float = PASS_SEARCH_WINDOW_MIN,
    step_min: float = PASS_SEARCH_STEP_MIN,
) -> list[Pass]:
    """Return every pass in [`start_min`, `start_min` + `window_min`] (minutes), by start time.

    Time is sampled every `step_min` minutes, so a start or end can be off by up to one step.
    Ties on `start_min` are ordered by satellite then hotspot ID, so the output is deterministic.
    """
    if window_min < 0:
        raise ValueError("window_min must not be negative")
    if step_min <= 0:
        raise ValueError("step_min must be positive")

    step_count = int(window_min / step_min)
    passes: list[Pass] = []
    for sat in satellites:
        radius = sat.state.footprint_radius_deg
        # Per target: the open pass as [start, end, min distance], or None when outside.
        open_passes: dict[int, list[float]] = {}
        for step in range(step_count + 1):
            t_min = start_min + step * step_min
            here = position(sat.state, t_min)
            for target in targets:
                distance = _distance_within(here, target, radius)
                current = open_passes.get(target.id)
                if distance is None:
                    if current is not None:
                        passes.append(_close(sat, target.id, open_passes.pop(target.id)))
                elif current is None:
                    open_passes[target.id] = [t_min, t_min, distance]
                else:
                    current[1] = t_min
                    current[2] = min(current[2], distance)
        # Passes still open at the last step were cut off by the end of the window.
        for target_id, current in open_passes.items():
            passes.append(_close(sat, target_id, current))

    passes.sort(key=lambda p: (p.start_min, p.satellite_id, p.hotspot_id))
    return passes


def _distance_within(here: GroundPoint, target: PassTarget, radius_deg: float) -> float | None:
    """Return the distance to `target` in degrees if inside `radius_deg`, else None."""
    # The great-circle distance is never smaller than the latitude difference, so a target
    # outside the latitude band is outside the footprint; this skips most haversine calls.
    if abs(here.lat_deg - target.lat_deg) > radius_deg:
        return None
    distance = angular_distance_deg(here, GroundPoint(target.lat_deg, target.lon_deg))
    return distance if distance <= radius_deg else None


def _close(sat: PassSatellite, hotspot_id: int, span: list[float]) -> Pass:
    return Pass(
        satellite_id=sat.id,
        hotspot_id=hotspot_id,
        sensor_type=sat.sensor_type,
        start_min=span[0],
        end_min=span[1],
        min_distance_deg=span[2],
    )
