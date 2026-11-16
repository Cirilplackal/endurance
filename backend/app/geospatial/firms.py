"""NASA FIRMS adapter: fetch active-fire hotspots for a bounding box and map them to our schema.

FIRMS area CSV API (checked 2026-11-16 at https://firms.modaps.eosdis.nasa.gov/api/area/):
- URL: `https://firms.modaps.eosdis.nasa.gov/api/area/csv/{MAP_KEY}/{SOURCE}/{west,south,east,north}/{DAY_RANGE}`.
- Sources include VIIRS_SNPP_NRT, VIIRS_NOAA20_NRT, VIIRS_NOAA21_NRT and MODIS_NRT. This module
  uses VIIRS_NOAA21_NRT (375 m), whose columns include latitude, longitude, bright_ti4, acq_date,
  acq_time (UTC, HHMM) and confidence (`l`/`low`, `n`/`nominal`, `h`/`high`).
- DAY_RANGE is 1 to 5 days. A MAP_KEY is required and free.
- Rate limit: 5000 transactions per 10 minutes; a wide area or several days can count as more
  than one. The hotspot service fetches a region at most once every 15 minutes.
- A bad key or a bad request comes back as plain text, not CSV, so a missing column is an error.

The URL contains the key, so no message here ever includes it.
"""

import csv
import io
from datetime import UTC, datetime

import httpx

from app.geospatial.bbox import Bbox
from app.schemas.hotspot import HotspotCreate, HotspotSource

FIRMS_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
# VIIRS_SNPP_NRT is not used: its data stopped on 2026-11-02 (FIRMS data_availability API).
# NOAA-20 (VIIRS_NOAA20_NRT) has the same columns and is the alternative if NOAA-21 ever lapses.
FIRMS_SOURCE = "VIIRS_NOAA21_NRT"
# Days of data to request, from 1 to 5.
DAY_RANGE = 1
# Seconds to wait for FIRMS before falling back to synthetic data.
TIMEOUT_S = 5.0

# FIRMS VIIRS confidence classes mapped to 0-1. FIRMS gives no number for VIIRS, so these are
# midpoints of what each class means: low is under 30%, nominal 30-80%, high above 80%.
VIIRS_CONFIDENCE = {"l": 0.15, "low": 0.15, "n": 0.55, "nominal": 0.55, "h": 0.9, "high": 0.9}


class FirmsError(Exception):
    """FIRMS could not be used: timeout, error status, or a response we cannot read."""


def _confidence(raw: str) -> float:
    """Map a FIRMS confidence (class name, or MODIS-style percent 0-100) to 0-1."""
    value = raw.strip().lower()
    if value in VIIRS_CONFIDENCE:
        return VIIRS_CONFIDENCE[value]
    return min(1.0, max(0.0, float(value) / 100.0))


def _detected_at(acq_date: str, acq_time: str) -> datetime:
    """Combine FIRMS `acq_date` (YYYY-MM-DD) and `acq_time` (HHMM, UTC) into a UTC datetime."""
    hhmm = acq_time.strip().zfill(4)
    return datetime.strptime(f"{acq_date.strip()} {hhmm}", "%Y-%m-%d %H%M").replace(tzinfo=UTC)


def parse_firms_csv(text: str, retrieved_at: datetime) -> list[HotspotCreate]:
    """Map FIRMS CSV text to hotspots; any malformed row raises `FirmsError`."""
    rows = list(csv.DictReader(io.StringIO(text)))
    hotspots: list[HotspotCreate] = []
    for row in rows:
        try:
            hotspots.append(
                HotspotCreate(
                    lat=float(row["latitude"]),
                    lon=float(row["longitude"]),
                    brightness_k=float(row["bright_ti4"]),
                    confidence=_confidence(row["confidence"]),
                    detected_at=_detected_at(row["acq_date"], row["acq_time"]),
                    source=HotspotSource.FIRMS,
                    retrieved_at=retrieved_at,
                    simulated=False,
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise FirmsError(f"FIRMS returned a row we cannot read: {type(exc).__name__}") from exc
    if not rows and not text.lstrip().lower().startswith("latitude"):
        # An empty area gives a header only; anything else (such as "Invalid MAP_KEY") is an error.
        raise FirmsError("FIRMS returned no CSV header")
    return hotspots


async def fetch_hotspots(
    client: httpx.AsyncClient, map_key: str, bbox: Bbox, retrieved_at: datetime
) -> list[HotspotCreate]:
    """Fetch the last day of VIIRS hotspots in `bbox` (degrees); raises `FirmsError` on failure."""
    west, south, east, north = bbox
    url = f"{FIRMS_URL}/{map_key}/{FIRMS_SOURCE}/{west},{south},{east},{north}/{DAY_RANGE}"
    try:
        response = await client.get(url, timeout=TIMEOUT_S)
    except httpx.TimeoutException as exc:
        raise FirmsError("FIRMS timed out") from exc
    except httpx.HTTPError as exc:
        # Not str(exc): some httpx messages repeat the URL, which holds the key.
        raise FirmsError(f"FIRMS request failed: {type(exc).__name__}") from exc
    if response.status_code != 200:
        raise FirmsError(f"FIRMS answered with status {response.status_code}")
    return parse_firms_csv(response.text, retrieved_at)
