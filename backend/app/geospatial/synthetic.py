"""Synthetic hotspots: invented fires in eight fire-prone regions, used when FIRMS is unavailable.

The points come from data/synthetic_incidents/incidents.geojson. Their detection time is the
previous UTC day plus the incident's `minute_of_day`, so refreshing within one day gives the
same rows and never duplicates them.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.geospatial.bbox import Bbox, contains
from app.schemas.hotspot import HotspotCreate, HotspotSource

INCIDENTS_FILE = Path("synthetic_incidents") / "incidents.geojson"


def load_synthetic_hotspots(
    data_dir: Path, now: datetime, bbox: Bbox | None = None
) -> list[HotspotCreate]:
    """Return the synthetic hotspots, inside `bbox` when given, timed relative to `now` (UTC)."""
    collection = json.loads((data_dir / INCIDENTS_FILE).read_text(encoding="utf-8"))
    # 1. Yesterday 00:00 UTC, so every detection is in the past and stable all day.
    day_start = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    day_start -= timedelta(days=1)

    hotspots = []
    for feature in collection["features"]:
        lon, lat = feature["geometry"]["coordinates"]
        if bbox is not None and not contains(bbox, lat, lon):
            continue
        properties = feature["properties"]
        hotspots.append(
            HotspotCreate(
                lat=lat,
                lon=lon,
                brightness_k=properties["brightness_k"],
                confidence=properties["confidence"],
                detected_at=day_start + timedelta(minutes=properties["minute_of_day"]),
                source=HotspotSource.SYNTHETIC,
                retrieved_at=now,
                simulated=True,
            )
        )
    return hotspots
