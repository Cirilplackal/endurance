"""Builders for the safety and planner tests: satellites, specs, assignments, passes, hotspots."""

from datetime import UTC, datetime
from typing import Any

from app.agents.safety import SatelliteSnapshot
from app.schemas.hotspot import HotspotRead, HotspotSource
from app.schemas.mission import Assignment, MissionPlan, MissionSpec, SensorType
from app.schemas.satellite import SatelliteStatus
from app.simulation.pass_finder import Pass

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
# Sim time the first pass starts, in minutes; any instant would do.
T0 = 1000.0


def sat(
    sat_id: int = 1,
    sensor: SensorType = SensorType.THERMAL,
    status: SatelliteStatus = SatelliteStatus.AVAILABLE,
    battery: float = 100.0,
    storage: float = 0.0,
) -> SatelliteSnapshot:
    """A satellite snapshot; by default a full, empty, available thermal satellite."""
    return SatelliteSnapshot(sat_id, sensor, status, battery, storage)


def spec(*capabilities: SensorType) -> MissionSpec:
    """A mission asking for `capabilities` (thermal by default)."""
    return MissionSpec(
        objective="Check the fires.",
        region_bbox=(0.0, 0.0, 10.0, 10.0),
        required_capabilities=list(capabilities or (SensorType.THERMAL,)),
    )


def assign(sat_id: int = 1, hotspot_id: int = 1, start_min: float = T0) -> Assignment:
    """One assignment."""
    return Assignment(
        satellite_id=sat_id, hotspot_id=hotspot_id, start_min=start_min, reason="A pass."
    )


def plan(*assignments: Assignment, planner: str = "llm") -> MissionPlan:
    """A plan of `assignments`."""
    return MissionPlan(
        assignments=list(assignments),
        summary="A plan.",
        planner=planner,
    )


def make_pass(
    sat_id: int = 1,
    hotspot_id: int = 1,
    start_min: float = T0,
    sensor: str = "thermal",
) -> Pass:
    """A candidate pass that starts at `start_min` and lasts two minutes."""
    return Pass(
        satellite_id=sat_id,
        hotspot_id=hotspot_id,
        sensor_type=sensor,
        start_min=start_min,
        end_min=start_min + 2.0,
        min_distance_deg=3.0,
    )


def hotspot(hotspot_id: int = 1, brightness: float = 350.0, confidence: float = 0.8) -> HotspotRead:
    """A stored hotspot."""
    values: dict[str, Any] = {
        "id": hotspot_id,
        "lat": 5.0,
        "lon": 5.0,
        "brightness_k": brightness,
        "confidence": confidence,
        "detected_at": NOW,
        "source": HotspotSource.SYNTHETIC,
        "retrieved_at": NOW,
        "simulated": True,
    }
    return HotspotRead(**values)
