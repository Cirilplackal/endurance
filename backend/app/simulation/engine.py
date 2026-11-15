"""Simulation engine: where a satellite is and what a capture costs it.

Pure functions over an immutable `SatelliteState`. The same inputs always give the
same output; nothing here reads a clock, a database or the network.
"""

import math
from dataclasses import dataclass, replace
from typing import NamedTuple

from app.simulation.constants import (
    CAPTURE_BATTERY_COST_PCT,
    CAPTURE_STORAGE_COST_PCT,
    EARTH_ROTATION_DEG_PER_MIN,
    FOOTPRINT_RADIUS_DEG,
    MAX_PCT,
    MIN_BATTERY_PCT,
    RECHARGE_PCT_PER_MIN,
)


@dataclass(frozen=True)
class SatelliteState:
    """Circular-orbit elements and resource levels of one simulated satellite."""

    inclination_deg: float
    # Right ascension of the ascending node, degrees.
    raan_deg: float
    period_min: float
    # Angle along the orbit from the ascending node at sim time 0, radians.
    phase_rad: float
    # Angular radius of the sensor footprint on the ground, degrees.
    footprint_radius_deg: float = FOOTPRINT_RADIUS_DEG
    # Percent, 0-100.
    battery_pct: float = MAX_PCT
    storage_pct: float = 0.0


class GroundPoint(NamedTuple):
    """A point on the ground: latitude in [-90, 90] and longitude in [-180, 180), degrees."""

    lat_deg: float
    lon_deg: float


def wrap_longitude_deg(lon_deg: float) -> float:
    """Wrap a longitude in degrees into [-180, 180)."""
    return (lon_deg + 180.0) % 360.0 - 180.0


def position(sat: SatelliteState, t_min: float) -> GroundPoint:
    """Return the point directly below `sat` at sim time `t_min` (minutes)."""
    # 1. Angle travelled along the orbit from the ascending node.
    along_rad = sat.phase_rad + 2.0 * math.pi * t_min / sat.period_min
    inclination_rad = math.radians(sat.inclination_deg)

    # 2. Tilt the orbit plane by the inclination: latitude peaks at the inclination.
    lat_rad = math.asin(math.sin(inclination_rad) * math.sin(along_rad))
    # Longitude measured from the ascending node, in the non-rotating frame.
    node_offset_rad = math.atan2(
        math.cos(inclination_rad) * math.sin(along_rad), math.cos(along_rad)
    )

    # 3. The Earth turns east under the orbit, so the ground track drifts west.
    lon_deg = sat.raan_deg + math.degrees(node_offset_rad) - EARTH_ROTATION_DEG_PER_MIN * t_min
    return GroundPoint(math.degrees(lat_rad), wrap_longitude_deg(lon_deg))


def angular_distance_deg(a: GroundPoint, b: GroundPoint) -> float:
    """Return the great-circle angle between two ground points, in degrees."""
    lat_a, lat_b = math.radians(a.lat_deg), math.radians(b.lat_deg)
    d_lat = lat_b - lat_a
    d_lon = math.radians(b.lon_deg - a.lon_deg)
    # Haversine form: stays accurate for the small angles a footprint check needs.
    h = math.sin(d_lat / 2.0) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(d_lon / 2.0) ** 2
    return math.degrees(2.0 * math.asin(math.sqrt(min(1.0, h))))


def in_footprint(sat: SatelliteState, t_min: float, lat_deg: float, lon_deg: float) -> bool:
    """Return whether the point (degrees) is inside the sensor footprint at `t_min` (minutes)."""
    target = GroundPoint(lat_deg, lon_deg)
    return angular_distance_deg(position(sat, t_min), target) <= sat.footprint_radius_deg


def can_capture(sat: SatelliteState) -> bool:
    """Return whether `sat` has the battery and storage for one capture."""
    return sat.battery_pct > MIN_BATTERY_PCT and sat.storage_pct < MAX_PCT


def apply_capture(sat: SatelliteState) -> SatelliteState:
    """Return `sat` after one capture: battery down 3%, storage up 5%, kept within 0-100."""
    return replace(
        sat,
        battery_pct=max(0.0, sat.battery_pct - CAPTURE_BATTERY_COST_PCT),
        storage_pct=min(MAX_PCT, sat.storage_pct + CAPTURE_STORAGE_COST_PCT),
    )


def recharge(sat: SatelliteState, dt_min: float) -> SatelliteState:
    """Return `sat` after charging for `dt_min` minutes at 0.04% per minute, capped at 100%."""
    if dt_min < 0:
        raise ValueError("dt_min must not be negative")
    return replace(sat, battery_pct=min(MAX_PCT, sat.battery_pct + RECHARGE_PCT_PER_MIN * dt_min))
