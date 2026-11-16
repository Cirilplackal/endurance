"""Unit tests for simulated sensor readings: shapes, determinism and ranges."""

import pytest

from app.simulation.observation import DATA_SIZE_MB, SimulatedReading, simulate_reading

SENSORS = ["optical", "radar", "thermal", "weather"]


def _reading(sensor: str, sat: int = 1, hotspot: int = 7, t: float = 100.0) -> SimulatedReading:
    return simulate_reading(sensor, sat, hotspot, 350.0, 0.8, t)


def test_thermal_reading_has_brightness_near_the_hotspot() -> None:
    reading = _reading("thermal").reading

    assert set(reading) == {"brightness_k"}
    assert abs(float(reading["brightness_k"]) - 350.0) <= 5.0


def test_optical_reading_has_smoke_and_resolution() -> None:
    reading = _reading("optical").reading

    assert set(reading) == {"smoke_visible", "resolution_m"}
    assert isinstance(reading["smoke_visible"], bool)
    assert 10.0 <= float(reading["resolution_m"]) <= 30.0


def test_radar_reading_has_a_burn_area() -> None:
    reading = _reading("radar").reading

    assert set(reading) == {"burn_area_km2"}
    assert 1.0 <= float(reading["burn_area_km2"]) <= 25.0


def test_weather_reading_has_cloud_wind_speed_and_direction() -> None:
    reading = _reading("weather").reading

    assert set(reading) == {"cloud_cover_pct", "wind_kph", "wind_dir_deg"}
    assert 0.0 <= float(reading["cloud_cover_pct"]) <= 100.0
    assert 5.0 <= float(reading["wind_kph"]) <= 50.0
    assert 0.0 <= float(reading["wind_dir_deg"]) <= 360.0


@pytest.mark.parametrize("sensor", SENSORS)
def test_same_inputs_always_give_the_same_reading(sensor: str) -> None:
    assert _reading(sensor) == _reading(sensor)


@pytest.mark.parametrize("sensor", SENSORS)
def test_a_different_time_gives_a_different_reading(sensor: str) -> None:
    readings = {str(_reading(sensor, t=100.0 + step).reading) for step in range(20)}

    assert len(readings) > 1


def test_a_different_satellite_or_hotspot_changes_the_reading() -> None:
    base = _reading("weather")

    assert _reading("weather", sat=2) != base
    assert _reading("weather", hotspot=8) != base


@pytest.mark.parametrize("sensor", SENSORS)
def test_confidence_is_a_fraction_and_data_size_depends_on_the_sensor(sensor: str) -> None:
    result = _reading(sensor)

    assert 0.0 <= result.confidence <= 1.0
    assert result.data_size_mb == DATA_SIZE_MB[sensor]


def test_stronger_detections_give_higher_confidence() -> None:
    weak = simulate_reading("thermal", 1, 1, 330.0, 0.1, 5.0).confidence
    strong = simulate_reading("thermal", 1, 1, 330.0, 0.95, 5.0).confidence

    assert strong > weak


def test_hotter_fires_give_a_larger_radar_burn_area() -> None:
    faint = simulate_reading("radar", 3, 1, 305.0, 0.5, 5.0).reading["burn_area_km2"]
    strong = simulate_reading("radar", 3, 1, 395.0, 0.5, 5.0).reading["burn_area_km2"]

    assert float(strong) > float(faint)


def test_unknown_sensor_is_rejected() -> None:
    with pytest.raises(ValueError, match="lidar"):
        simulate_reading("lidar", 1, 1, 350.0, 0.5, 0.0)
