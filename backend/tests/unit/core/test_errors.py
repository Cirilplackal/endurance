"""Unit tests for the common error format."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import NotFoundError, register_error_handlers


def _client() -> TestClient:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/missing")
    async def missing() -> None:
        raise NotFoundError("Satellite 9 does not exist.")

    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/items/{item_id}")
    async def item(item_id: int) -> int:
        return item_id

    return TestClient(app, raise_server_exceptions=False)


def test_app_error_uses_common_shape() -> None:
    response = _client().get("/missing")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Satellite 9 does not exist."}
    }


def test_unknown_route_uses_common_shape() -> None:
    response = _client().get("/nowhere")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_validation_error_names_the_field() -> None:
    response = _client().get("/items/abc")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"].startswith("path.item_id:")


def test_unexpected_error_hides_internal_detail() -> None:
    response = _client().get("/broken")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert "secret" not in error["message"]
