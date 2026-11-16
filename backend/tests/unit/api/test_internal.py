"""Unit tests for POST /internal/passes request validation; no database is needed."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _post(body: dict[str, Any]) -> Any:
    with TestClient(create_app(Settings(_env_file=None))) as client:
        return client.post("/internal/passes", json=body)


@pytest.mark.parametrize(
    "bbox",
    [
        [-10.0, 50.0, 10.0, 40.0],  # south is north of north
        [-10.0, 40.0, 10.0, 40.0],  # zero height
        [-200.0, 30.0, 10.0, 50.0],  # longitude out of range
        [-10.0, -95.0, 10.0, 50.0],  # latitude out of range
        [-10.0, 30.0, 10.0],  # too few numbers
    ],
)
def test_invalid_bounding_box_is_rejected_in_the_common_error_shape(bbox: list[float]) -> None:
    response = _post({"region_bbox": bbox})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_missing_bounding_box_is_rejected() -> None:
    assert _post({}).status_code == 422


@pytest.mark.parametrize("window", [0, -5, 1441, "soon"])
def test_invalid_window_is_rejected(window: object) -> None:
    response = _post({"region_bbox": [-10.0, 30.0, 10.0, 50.0], "window_min": window})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_passes_route_appears_in_openapi_schema() -> None:
    paths = create_app(Settings(_env_file=None)).openapi()["paths"]

    assert "post" in paths["/internal/passes"]
