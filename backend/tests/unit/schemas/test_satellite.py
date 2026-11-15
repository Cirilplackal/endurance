"""Unit tests for the satellite schemas."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.models import Satellite
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteRead, SatelliteStatus


def _orion(**overrides: object) -> Satellite:
    values: dict[str, object] = {
        "id": 1,
        "name": "ORION",
        "callsign": "ORN-01",
        "capability": "Optical imaging",
        "sensor_type": SensorType.OPTICAL,
        "status": SatelliteStatus.AVAILABLE,
        "inclination_deg": 65.0,
        "raan_deg": 0.0,
        "period_min": 95.0,
        "phase_rad": 0.0,
        "altitude_km": 526.0,
        "footprint_radius_deg": 8.0,
        "battery_pct": 100.0,
        "storage_pct": 0.0,
        "updated_at": datetime(2026, 11, 16, tzinfo=UTC),
    }
    return Satellite(**(values | overrides))


def test_satellite_read_is_built_from_a_table_row() -> None:
    read = SatelliteRead.model_validate(_orion())

    assert (read.id, read.callsign, read.sensor_type, read.status) == (
        1,
        "ORN-01",
        SensorType.OPTICAL,
        SatelliteStatus.AVAILABLE,
    )


def test_satellite_read_is_labelled_simulated() -> None:
    read = SatelliteRead.model_validate(_orion())

    assert read.model_dump(mode="json")["simulated"] is True


def test_satellite_read_rejects_battery_above_100_percent() -> None:
    with pytest.raises(ValidationError):
        SatelliteRead.model_validate(_orion(battery_pct=120.0))


def test_satellite_status_values_match_contract() -> None:
    assert [s.value for s in SatelliteStatus] == ["available", "tasked", "offline"]
