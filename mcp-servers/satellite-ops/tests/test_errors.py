"""Backend failures must reach the model as tool errors that name the problem."""

from typing import Any

import httpx
import pytest

from tests.conftest import FakeBackend
from tests.helpers import backend_down, call_tool

BBOX = [-123.5, 38.5, -120.5, 41.5]
ALL_CALLS: dict[str, dict[str, Any]] = {
    "list_satellites": {},
    "get_satellite_status": {"satellite_id": 1},
    "get_hotspots": {"region_bbox": BBOX},
    "find_passes": {"region_bbox": BBOX},
    "simulate_observation": {"satellite_id": 1, "hotspot_id": 7, "at_min": 510.0},
}


def _text(result: Any) -> str:
    return str(result.content[0].text)


async def test_unknown_satellite_is_a_tool_error_that_names_it(backend: FakeBackend) -> None:
    result = await call_tool(backend, "get_satellite_status", {"satellite_id": 99})

    assert result.is_error
    assert "Satellite 99 does not exist" in _text(result)


@pytest.mark.parametrize("name", sorted(ALL_CALLS))
async def test_every_tool_reports_a_backend_that_is_down(name: str) -> None:
    result = await call_tool(backend_down, name, ALL_CALLS[name])

    assert result.is_error
    assert "backend is not reachable" in _text(result)
    assert "http://backend.test" in _text(result)


async def test_a_backend_timeout_names_the_five_second_limit() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    result = await call_tool(slow, "list_satellites", {})

    assert result.is_error
    assert "did not answer within 5 seconds" in _text(result)


async def test_a_backend_validation_error_passes_its_message_on() -> None:
    def reject(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422, json={"error": {"code": "validation_error", "message": "body.region_bbox: bad"}}
        )

    result = await call_tool(reject, "find_passes", {"region_bbox": BBOX})

    assert result.is_error
    assert "body.region_bbox: bad" in _text(result)


async def test_capture_outside_the_footprint_is_refused_with_the_reason(
    backend: FakeBackend,
) -> None:
    result = await call_tool(
        backend, "simulate_observation", {"satellite_id": 1, "hotspot_id": 7, "at_min": -1}
    )

    assert result.is_error
    assert "out of the footprint" in _text(result)


async def test_capture_by_a_satellite_that_cannot_capture_is_refused_with_the_reason(
    backend: FakeBackend,
) -> None:
    result = await call_tool(
        backend, "simulate_observation", {"satellite_id": 2, "hotspot_id": 7, "at_min": 510}
    )

    assert result.is_error
    assert "storage is full" in _text(result)


async def test_a_server_error_without_a_body_names_the_status() -> None:
    def broken(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="<html>oops</html>")

    result = await call_tool(broken, "list_satellites", {})

    assert result.is_error
    assert "status 500" in _text(result)


async def test_an_unreadable_success_body_is_a_tool_error() -> None:
    def garbage(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    result = await call_tool(garbage, "list_satellites", {})

    assert result.is_error
    assert "not JSON" in _text(result)


async def test_a_response_with_the_wrong_shape_is_a_tool_error() -> None:
    def odd(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": True})

    result = await call_tool(odd, "list_satellites", {})

    assert result.is_error
    assert "does not understand" in _text(result)
