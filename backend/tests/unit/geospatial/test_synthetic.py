"""Unit tests for the synthetic hotspot loader and its data file."""

from datetime import UTC, datetime

from app.core.config import Settings
from app.geospatial.synthetic import load_synthetic_hotspots

DATA_DIR = Settings(_env_file=None).data_dir
NOW = datetime(2026, 11, 16, 12, 30, tzinfo=UTC)


def test_data_file_has_forty_incidents() -> None:
    assert len(load_synthetic_hotspots(DATA_DIR, NOW)) == 40


def test_every_synthetic_hotspot_is_labelled_simulated() -> None:
    hotspots = load_synthetic_hotspots(DATA_DIR, NOW)

    assert all(h.simulated and h.source == "synthetic" for h in hotspots)
    assert all(h.retrieved_at == NOW for h in hotspots)


def test_detections_fall_on_the_previous_utc_day() -> None:
    hotspots = load_synthetic_hotspots(DATA_DIR, NOW)

    assert all(h.detected_at.date() == datetime(2026, 11, 15).date() for h in hotspots)
    assert all(h.detected_at < NOW for h in hotspots)


def test_detection_times_do_not_change_within_a_day() -> None:
    morning = load_synthetic_hotspots(DATA_DIR, datetime(2026, 11, 16, 1, 0, tzinfo=UTC))
    night = load_synthetic_hotspots(DATA_DIR, datetime(2026, 11, 16, 23, 0, tzinfo=UTC))

    assert [h.detected_at for h in morning] == [h.detected_at for h in night]


REGION_CENTRES = [
    (40.0, -122.0),  # northern California
    (-8.0, -60.0),  # Amazon basin
    (40.2, -8.0),  # Portugal
    (4.0, 22.0),  # central Africa
    (58.0, 105.0),  # Siberia
    (-37.0, 147.0),  # south-east Australia
    (-2.0, 114.0),  # Kalimantan
    (55.0, -115.0),  # Alberta
]


def test_incidents_are_five_per_region_in_eight_regions() -> None:
    hotspots = load_synthetic_hotspots(DATA_DIR, NOW)

    for lat, lon in REGION_CENTRES:
        near = [h for h in hotspots if abs(h.lat - lat) <= 1.0 and abs(h.lon - lon) <= 1.0]
        assert len(near) == 5


def test_bbox_keeps_only_incidents_inside_it() -> None:
    # Roughly Portugal.
    portugal = load_synthetic_hotspots(DATA_DIR, NOW, (-10.0, 38.0, -6.0, 42.5))

    assert len(portugal) == 5
    assert all(-10.0 <= h.lon <= -6.0 and 38.0 <= h.lat <= 42.5 for h in portugal)


def test_bbox_over_the_ocean_finds_nothing() -> None:
    assert load_synthetic_hotspots(DATA_DIR, NOW, (-40.0, -10.0, -30.0, 0.0)) == []
