"""Unit tests for POST /internal/observations request validation; no database is needed."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"satellite_id": 1, "hotspot_id": 1},
        {"satellite_id": 0, "hotspot_id": 1, "at_min": 5},
        {"satellite_id": 1, "hotspot_id": -2, "at_min": 5},
        {"satellite_id": 1, "hotspot_id": 1, "at_min": "now"},
        {"satellite_id": 1, "hotspot_id": 1, "at_min": 5, "mission_id": 0},
    ],
)
def test_invalid_observation_request_is_rejected_in_the_common_error_shape(
    body: dict[str, Any],
) -> None:
    with _client() as client:
        response = client.post("/internal/observations", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_non_finite_capture_time_is_rejected() -> None:
    with _client() as client:
        response = client.post(
            "/internal/observations",
            content='{"satellite_id": 1, "hotspot_id": 1, "at_min": NaN}',
            headers={"content-type": "application/json"},
        )

    assert response.status_code == 422


def test_observations_route_appears_in_openapi_schema() -> None:
    paths = create_app(Settings(_env_file=None)).openapi()["paths"]

    assert "post" in paths["/internal/observations"]
