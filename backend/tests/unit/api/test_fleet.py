"""Unit tests for the fleet routes that need no database: OpenAPI and query validation."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


def test_fleet_routes_appear_in_openapi_schema() -> None:
    paths = create_app(Settings(_env_file=None)).openapi()["paths"]

    assert "get" in paths["/fleet"]
    assert "get" in paths["/fleet/{satellite_id}"]


def test_docs_page_is_served() -> None:
    with _client() as client:
        response = client.get("/docs")

    assert response.status_code == 200


def test_fleet_rejects_non_finite_sim_time_in_common_error_format() -> None:
    with _client() as client:
        response = client.get("/fleet", params={"at": "nan"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_fleet_satellite_rejects_non_numeric_id_in_common_error_format() -> None:
    with _client() as client:
        response = client.get("/fleet/orion")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
