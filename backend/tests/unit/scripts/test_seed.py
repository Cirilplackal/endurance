"""Unit tests for loading the fleet profiles used by the seed script."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.mission import SensorType
from scripts.seed import FLEET_FILE, load_profiles


def _write_fleet(data_dir: Path, content: str) -> None:
    path = data_dir / FLEET_FILE
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")


def test_repo_fleet_file_holds_the_four_contract_satellites() -> None:
    profiles = load_profiles(Settings().data_dir)

    # Columns: id, name, callsign, sensor, inclination (deg), RAAN (deg), period (min), phase (rad).
    assert [
        (
            p.id,
            p.name,
            p.callsign,
            p.sensor_type,
            p.inclination_deg,
            p.raan_deg,
            p.period_min,
            p.phase_rad,
        )
        for p in profiles
    ] == [
        (1, "ORION", "ORN-01", SensorType.OPTICAL, 65, 0, 95, 0),
        (2, "TARS", "TRS-02", SensorType.RADAR, 72, 45, 98, 1.6),
        (3, "PEGASUS", "PGS-03", SensorType.THERMAL, 60, 90, 92, 3.1),
        (4, "OBLIVION", "OBL-04", SensorType.WEATHER, 78, 135, 101, 4.7),
    ]


def test_repo_fleet_uses_default_footprint_radius_of_8_degrees() -> None:
    profiles = load_profiles(Settings().data_dir)

    assert {p.footprint_radius_deg for p in profiles} == {8}


def test_load_profiles_rejects_unknown_sensor_type(tmp_path: Path) -> None:
    _write_fleet(
        tmp_path,
        '[{"id": 1, "name": "X", "callsign": "X-01", "capability": "Lidar",'
        ' "sensor_type": "lidar", "inclination_deg": 65, "raan_deg": 0, "period_min": 95,'
        ' "phase_rad": 0, "altitude_km": 526, "footprint_radius_deg": 8}]',
    )

    with pytest.raises(ValidationError):
        load_profiles(tmp_path)


def test_load_profiles_rejects_missing_orbital_element(tmp_path: Path) -> None:
    _write_fleet(
        tmp_path,
        '[{"id": 1, "name": "X", "callsign": "X-01", "capability": "Optical imaging",'
        ' "sensor_type": "optical", "inclination_deg": 65, "raan_deg": 0,'
        ' "phase_rad": 0, "altitude_km": 526, "footprint_radius_deg": 8}]',
    )

    with pytest.raises(ValidationError):
        load_profiles(tmp_path)
