"""Shared fixtures: a fake ENDURANCE backend on httpx.MockTransport, and MCP clients for it.

Nothing here opens a network connection; the server talks to the fake through its client.
"""

import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest

SATELLITES = [
    ("ORION", "ORN-01", "Optical imaging", "optical"),
    ("TARS", "TRS-02", "Radar (SAR)", "radar"),
    ("PEGASUS", "PGS-03", "Thermal imaging", "thermal"),
    ("OBLIVION", "OBL-04", "Weather", "weather"),
]
HOTSPOT = {
    "id": 7,
    "lat": 40.1,
    "lon": -122.1,
    "brightness_k": 351.2,
    "confidence": 0.8,
    "detected_at": "2026-11-15T10:00:00Z",
    "source": "synthetic",
    "retrieved_at": "2026-11-16T12:00:00Z",
    "simulated": True,
}


def _satellite(index: int) -> dict[str, Any]:
    name, callsign, capability, sensor = SATELLITES[index]
    return {
        "id": index + 1,
        "name": name,
        "callsign": callsign,
        "capability": capability,
        "sensor_type": sensor,
        "status": "available",
        "battery_pct": 100.0,
        "storage_pct": 0.0,
        "inclination_deg": 65.0,
        "raan_deg": 0.0,
        "period_min": 95.0,
        "phase_rad": 0.0,
        "altitude_km": 526.0,
        "footprint_radius_deg": 8.0,
        "updated_at": "2026-11-16T12:00:00Z",
        "simulated": True,
    }


def _error(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


@dataclass
class FakeBackend:
    """Answers the five backend routes the tools call, and records every request."""

    requests: list[httpx.Request] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        body = json.loads(request.content) if request.content else {}

        if path == "/fleet":
            satellites = [
                {**_satellite(i), "position": {"lat_deg": 1.0, "lon_deg": 2.0}} for i in range(4)
            ]
            return httpx.Response(
                200, json={"sim_time_min": 500.0, "simulated": True, "satellites": satellites}
            )
        if path.startswith("/fleet/"):
            satellite_id = int(path.rsplit("/", 1)[1])
            if not 1 <= satellite_id <= 4:
                return _error(404, "not_found", f"Satellite {satellite_id} does not exist.")
            return httpx.Response(
                200,
                json={
                    **_satellite(satellite_id - 1),
                    "position": {"lat_deg": 10.5, "lon_deg": -20.25},
                    "sim_time_min": 500.0,
                },
            )
        if path == "/hotspots":
            if request.url.params.get("bbox") == "bad":
                return _error(422, "validation_error", "query.bbox: invalid bounding box")
            return httpx.Response(
                200, json={"retrieved_at": "2026-11-16T12:00:00Z", "hotspots": [HOTSPOT]}
            )
        if path == "/internal/passes":
            return httpx.Response(
                200,
                json={
                    "sim_time_min": 500.0,
                    "window_min": body.get("window_min", 1440.0),
                    "simulated": True,
                    "passes": [
                        {
                            "satellite_id": 1,
                            "hotspot_id": 7,
                            "sensor_type": "optical",
                            "start_min": 510.0,
                            "end_min": 512.0,
                            "min_distance_deg": 3.2,
                        }
                    ],
                },
            )
        if path == "/internal/observations":
            if body["at_min"] < 0:
                return _error(409, "hotspot_not_in_footprint", "Hotspot 7 is out of the footprint.")
            if body["satellite_id"] == 2:
                return _error(
                    409, "satellite_cannot_capture", "TRS-02 cannot capture: storage is full."
                )
            return httpx.Response(
                200,
                json={
                    "mission_id": body.get("mission_id"),
                    "observation_id": 21 if body.get("mission_id") else None,
                    "satellite_id": body["satellite_id"],
                    "sensor_type": "optical",
                    "hotspot_id": body["hotspot_id"],
                    "captured_at_min": body["at_min"],
                    "footprint_lat": 40.0,
                    "footprint_lon": -122.0,
                    "reading": {"smoke_visible": True, "resolution_m": 14.5},
                    "confidence": 0.74,
                    "data_size_mb": 120.0,
                    "simulated": True,
                    "persisted": body.get("mission_id") is not None,
                },
            )
        return _error(404, "not_found", "Not Found")


@pytest.fixture
def backend() -> FakeBackend:
    """The fake backend; tests pass it to `call_tool` and read the requests it recorded."""
    return FakeBackend()
