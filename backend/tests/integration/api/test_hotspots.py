"""Integration tests for GET /hotspots: stored hotspots in Postgres, with a fake FIRMS."""

from typing import Any

import httpx
import pytest

# Around northern California: five synthetic incidents.
CALIFORNIA = "-123.5,38.5,-120.5,41.5"
OCEAN = "-40,-10,-30,0"
FIRMS_CSV = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,"
    "confidence,version,bright_ti5,frp,daynight\n"
    "40.1,-122.1,345.6,0.39,0.36,2026-11-16,0942,N,VIIRS,n,2.0NRT,290.1,4.2,N\n"
    "40.5,-121.7,367.2,0.40,0.37,2026-11-16,1318,N,VIIRS,h,2.0NRT,301.4,12.8,D\n"
)


class CountingFirms:
    """A FIRMS stand-in that counts requests and always returns two hotspots."""

    def __init__(self) -> None:
        self.requests = 0

    def transport(self) -> httpx.MockTransport:
        def handle(_request: httpx.Request) -> httpx.Response:
            self.requests += 1
            return httpx.Response(200, text=FIRMS_CSV)

        return httpx.MockTransport(handle)


@pytest.fixture
def firms() -> CountingFirms:
    return CountingFirms()


async def _get(client: httpx.AsyncClient, **params: str) -> dict[str, Any]:
    response = await client.get("/hotspots", params=params)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def test_region_without_a_key_returns_its_synthetic_hotspots(
    client: httpx.AsyncClient,
) -> None:
    body = await _get(client, bbox=CALIFORNIA)

    assert len(body["hotspots"]) == 5
    assert all(h["source"] == "synthetic" and h["simulated"] is True for h in body["hotspots"])
    assert body["retrieved_at"] is not None


async def test_every_hotspot_carries_source_and_retrieved_at(client: httpx.AsyncClient) -> None:
    body = await _get(client, bbox=CALIFORNIA)

    for hotspot in body["hotspots"]:
        assert set(hotspot) == {
            "id",
            "lat",
            "lon",
            "brightness_k",
            "confidence",
            "detected_at",
            "source",
            "retrieved_at",
            "simulated",
            "observed_at_min",
        }


async def test_hotspots_are_ordered_strongest_first(client: httpx.AsyncClient) -> None:
    brightness = [h["brightness_k"] for h in (await _get(client, bbox=CALIFORNIA))["hotspots"]]

    assert brightness == sorted(brightness, reverse=True)


async def test_region_with_no_hotspots_returns_an_empty_list(client: httpx.AsyncClient) -> None:
    body = await _get(client, bbox=OCEAN)

    assert body["hotspots"] == []
    assert body["retrieved_at"] is not None


async def test_without_a_bbox_returns_every_stored_hotspot(client: httpx.AsyncClient) -> None:
    body = await _get(client)

    assert len(body["hotspots"]) == 40
    assert body["retrieved_at"] is not None


async def test_invalid_bbox_returns_422_in_the_common_error_shape(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/hotspots", params={"bbox": "10,50,20,40"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


class TestWithAFirmsKey:
    """The app is configured with a FIRMS key, answered by a counting fake."""

    @pytest.fixture
    def firms_key(self) -> str:
        return "KEY"

    @pytest.fixture
    def firms_transport(self, firms: CountingFirms) -> httpx.MockTransport:
        return firms.transport()

    async def test_region_with_a_key_returns_firms_hotspots(
        self, client: httpx.AsyncClient, firms: CountingFirms
    ) -> None:
        body = await _get(client, bbox=CALIFORNIA)

        assert firms.requests == 1
        assert [h["brightness_k"] for h in body["hotspots"]] == [367.2, 345.6]
        assert all(h["source"] == "firms" and h["simulated"] is False for h in body["hotspots"])

    async def test_without_a_bbox_no_firms_call_is_made(
        self, client: httpx.AsyncClient, firms: CountingFirms
    ) -> None:
        await _get(client)

        assert firms.requests == 0

    async def test_asking_for_the_same_region_twice_calls_firms_once(
        self, client: httpx.AsyncClient, firms: CountingFirms
    ) -> None:
        first = await _get(client, bbox=CALIFORNIA)
        second = await _get(client, bbox=CALIFORNIA)

        assert firms.requests == 1
        assert first["hotspots"] == second["hotspots"]
        assert first["retrieved_at"] == second["retrieved_at"]


class TestWhenFirmsFails:
    """A key is set but FIRMS answers with an error: the region falls back to synthetic."""

    @pytest.fixture
    def firms_key(self) -> str:
        return "KEY"

    @pytest.fixture
    def firms_transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(lambda _request: httpx.Response(500, text="boom"))

    async def test_region_falls_back_to_its_synthetic_hotspots(
        self, client: httpx.AsyncClient
    ) -> None:
        body = await _get(client, bbox=CALIFORNIA)

        assert len(body["hotspots"]) == 5
        assert all(h["source"] == "synthetic" and h["simulated"] is True for h in body["hotspots"])
