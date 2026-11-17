"""Typed inputs and outputs of the five tools. Each becomes part of the tool's JSON schema.

Results carry `simulated` or `source` exactly as the backend returned them.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

SensorType = Literal["optical", "radar", "thermal", "weather"]

# West, south, east, north in degrees; west may exceed east across the antimeridian.
RegionBbox = Annotated[
    list[float],
    Field(
        min_length=4,
        max_length=4,
        description=(
            "Region as [west, south, east, north] in degrees, e.g. [-123.5, 38.5, -120.5, 41.5]."
        ),
    ),
]


class Position(BaseModel):
    """Point on the ground below a satellite, in degrees."""

    lat_deg: float
    lon_deg: float


class SatelliteSummary(BaseModel):
    """One satellite: what it can do and how ready it is."""

    id: int
    name: str
    callsign: str
    capability: str
    sensor_type: SensorType
    status: Literal["available", "tasked", "offline"]
    # Percent, 0 to 100.
    battery_pct: float
    storage_pct: float
    simulated: bool


class SatelliteList(BaseModel):
    """The whole fleet."""

    # Sim minutes since the sim epoch.
    sim_time_min: float
    simulated: bool
    satellites: list[SatelliteSummary]


class SatelliteStatus(SatelliteSummary):
    """One satellite with its orbit and current position."""

    inclination_deg: float
    period_min: float
    altitude_km: float
    # Angular radius of the sensor footprint on the ground, in degrees.
    footprint_radius_deg: float
    position: Position
    sim_time_min: float


class Hotspot(BaseModel):
    """A detected fire. `source` is "firms" (real) or "synthetic" (simulated)."""

    id: int
    lat: float
    lon: float
    brightness_k: float
    # 0 (unlikely a fire) to 1 (certain).
    confidence: float
    detected_at: str
    source: Literal["firms", "synthetic"]
    retrieved_at: str
    simulated: bool


class HotspotList(BaseModel):
    """Hotspots in a region, strongest first."""

    retrieved_at: str | None = None
    hotspots: list[Hotspot]


class SatellitePass(BaseModel):
    """A period in which a hotspot is inside a satellite's footprint, in sim minutes."""

    satellite_id: int
    hotspot_id: int
    sensor_type: SensorType
    start_min: float
    end_min: float
    # Closest approach during the pass, in degrees.
    min_distance_deg: float


class PassList(BaseModel):
    """Candidate passes ordered by start time."""

    sim_time_min: float
    window_min: float
    simulated: bool
    passes: list[SatellitePass]


class Observation(BaseModel):
    """A simulated capture: stored and charged with a mission ID, a preview without one."""

    mission_id: int | None
    # The stored row; null for a preview.
    observation_id: int | None = None
    satellite_id: int
    sensor_type: SensorType
    hotspot_id: int
    captured_at_min: float
    footprint_lat: float
    footprint_lon: float
    # Values depend on the sensor, for example {"brightness_k": 351.2} for thermal.
    reading: dict[str, float | bool]
    confidence: float
    data_size_mb: float
    simulated: bool
    persisted: bool
