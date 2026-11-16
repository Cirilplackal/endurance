"""Unit tests for GET /hotspots query validation; no database is needed."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize(
    "bbox",
    [
        "10,50,20,40",  # south is north of north
        "10,40,20,40",  # zero height
        "-200,30,10,50",  # longitude out of range
        "-10,-95,10,50",  # latitude out of range
        "1,2,3",  # too few numbers
        "1,2,3,4,5",  # too many numbers
        "a,b,c,d",  # not numbers
        "nan,30,10,50",  # not finite
        "",  # empty
    ],
)
def test_invalid_bbox_is_rejected_in_the_common_error_shape(bbox: str) -> None:
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/hotspots", params={"bbox": bbox})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"].startswith("query.bbox:")


def test_hotspots_route_appears_in_openapi_schema() -> None:
    paths = create_app(Settings(_env_file=None)).openapi()["paths"]

    assert "get" in paths["/hotspots"]
