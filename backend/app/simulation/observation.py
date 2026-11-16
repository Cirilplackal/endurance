"""Simulated sensor readings: what a satellite would measure of a hotspot at a sim time.

Pure and deterministic. The same satellite, hotspot and time always give the same reading,
because every "random" value is taken from a hash of those inputs; no random generator and
no clock is used. Reading shapes follow docs/contracts.md, section 4.
"""

import hashlib
from dataclasses import dataclass

# Data a capture adds to onboard storage, in megabytes, by sensor.
DATA_SIZE_MB = {"optical": 120.0, "radar": 250.0, "thermal": 40.0, "weather": 20.0}


@dataclass(frozen=True)
class SimulatedReading:
    """A simulated measurement: sensor-specific values, confidence (0-1) and data size (MB)."""

    reading: dict[str, float | bool]
    confidence: float
    data_size_mb: float


def _unit_values(satellite_id: int, hotspot_id: int, t_min: float, count: int) -> list[float]:
    """Return `count` repeatable values in [0, 1) derived from the inputs."""
    digest = hashlib.sha256(f"{satellite_id}:{hotspot_id}:{t_min:.3f}".encode()).digest()
    # Four bytes per value gives 32 bits of resolution; a SHA-256 digest holds eight values.
    return [int.from_bytes(digest[i * 4 : i * 4 + 4], "big") / 2**32 for i in range(count)]


def simulate_reading(
    sensor_type: str,
    satellite_id: int,
    hotspot_id: int,
    hotspot_brightness_k: float,
    hotspot_confidence: float,
    t_min: float,
) -> SimulatedReading:
    """Return the simulated reading for one capture; raises `ValueError` for an unknown sensor."""
    if sensor_type not in DATA_SIZE_MB:
        raise ValueError(f"unknown sensor type: {sensor_type}")
    u = _unit_values(satellite_id, hotspot_id, t_min, 4)

    reading: dict[str, float | bool]
    if sensor_type == "thermal":
        # Within 5 kelvin of the brightness the hotspot was detected at.
        reading = {"brightness_k": round(hotspot_brightness_k + (u[0] - 0.5) * 10.0, 1)}
    elif sensor_type == "optical":
        # A more confident fire is more likely to show smoke.
        reading = {
            "smoke_visible": u[0] < 0.3 + 0.6 * hotspot_confidence,
            "resolution_m": round(10.0 + u[1] * 20.0, 1),
        }
    elif sensor_type == "radar":
        # A hotter fire burns a larger area; 300 K is a faint fire and 400 K a strong one.
        strength = min(1.0, max(0.1, (hotspot_brightness_k - 300.0) / 100.0))
        reading = {"burn_area_km2": round(1.0 + 24.0 * strength * (0.5 + 0.5 * u[0]), 2)}
    else:
        reading = {
            "cloud_cover_pct": round(u[0] * 100.0, 1),
            "wind_kph": round(5.0 + u[1] * 45.0, 1),
            "wind_dir_deg": round(u[2] * 360.0, 1),
        }

    # Confidence follows the detection's own confidence, with a small repeatable variation.
    confidence = round(min(1.0, max(0.0, 0.7 * hotspot_confidence + 0.3 * u[3])), 3)
    return SimulatedReading(reading, confidence, DATA_SIZE_MB[sensor_type])
