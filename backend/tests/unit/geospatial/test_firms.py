"""Unit tests for the FIRMS adapter, against recorded responses and a mock transport."""

from datetime import UTC, datetime

import httpx
import pytest

from app.geospatial.firms import FirmsError, fetch_hotspots, parse_firms_csv

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
BBOX = (-123.0, 39.0, -121.0, 41.0)

# A VIIRS_NOAA21_NRT response as FIRMS sends it (trimmed to three rows).
HEADER = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,"
    "confidence,version,bright_ti5,frp,daynight"
)
RECORDED_CSV = (
    HEADER
    + """
40.12345,-122.05432,345.6,0.39,0.36,2026-11-16,0942,N,VIIRS,n,2.0NRT,290.1,4.2,N
40.50000,-121.75000,367.2,0.40,0.37,2026-11-16,1318,N,VIIRS,h,2.0NRT,301.4,12.8,D
39.90000,-122.40000,331.0,0.41,0.38,2026-11-16,0005,N,VIIRS,l,2.0NRT,288.0,1.1,N
"""
)
HEADER_ONLY = RECORDED_CSV.splitlines()[0] + "\n"


def _client(handler: httpx.MockTransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=handler)


def test_recorded_response_maps_to_firms_hotspots() -> None:
    hotspots = parse_firms_csv(RECORDED_CSV, NOW)

    assert len(hotspots) == 3
    first = hotspots[0]
    assert (first.lat, first.lon, first.brightness_k) == (40.12345, -122.05432, 345.6)
    assert first.source == "firms"
    assert first.simulated is False
    assert first.retrieved_at == NOW
    assert first.detected_at == datetime(2026, 11, 16, 9, 42, tzinfo=UTC)


def test_viirs_confidence_classes_map_to_zero_to_one() -> None:
    confidences = [h.confidence for h in parse_firms_csv(RECORDED_CSV, NOW)]

    assert confidences == [0.55, 0.9, 0.15]


def test_modis_percent_confidence_is_scaled() -> None:
    row = RECORDED_CSV.replace(",n,2.0NRT", ",85,2.0NRT")

    assert parse_firms_csv(row, NOW)[0].confidence == 0.85


def test_short_acquisition_time_is_zero_padded() -> None:
    assert parse_firms_csv(RECORDED_CSV, NOW)[2].detected_at.hour == 0
    assert parse_firms_csv(RECORDED_CSV, NOW)[2].detected_at.minute == 5


def test_header_only_response_means_no_fires() -> None:
    assert parse_firms_csv(HEADER_ONLY, NOW) == []


def test_malformed_row_raises() -> None:
    broken = RECORDED_CSV.replace("345.6", "hot")

    with pytest.raises(FirmsError):
        parse_firms_csv(broken, NOW)


def test_plain_text_error_body_raises() -> None:
    with pytest.raises(FirmsError):
        parse_firms_csv("Invalid MAP_KEY.", NOW)


async def test_fetch_requests_the_area_csv_url_and_parses_the_answer() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text=RECORDED_CSV)

    async with _client(httpx.MockTransport(handler)) as client:
        hotspots = await fetch_hotspots(client, "KEY123", BBOX, NOW)

    assert len(hotspots) == 3
    assert str(seen[0].url) == (
        "https://firms.modaps.eosdis.nasa.gov/api/area/csv/KEY123/VIIRS_NOAA21_NRT/"
        "-123.0,39.0,-121.0,41.0/1"
    )


async def test_fetch_error_status_raises_without_the_key() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="forbidden")

    async with _client(httpx.MockTransport(handler)) as client:
        with pytest.raises(FirmsError) as info:
            await fetch_hotspots(client, "SECRETKEY", BBOX, NOW)

    assert "403" in str(info.value)
    assert "SECRETKEY" not in str(info.value)


async def test_fetch_timeout_raises_without_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    async with _client(httpx.MockTransport(handler)) as client:
        with pytest.raises(FirmsError) as info:
            await fetch_hotspots(client, "SECRETKEY", BBOX, NOW)

    assert "timed out" in str(info.value)
    assert "SECRETKEY" not in str(info.value)


async def test_fetch_connection_failure_raises_without_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to https://x/SECRETKEY", request=request)

    async with _client(httpx.MockTransport(handler)) as client:
        with pytest.raises(FirmsError) as info:
            await fetch_hotspots(client, "SECRETKEY", BBOX, NOW)

    assert "SECRETKEY" not in str(info.value)
