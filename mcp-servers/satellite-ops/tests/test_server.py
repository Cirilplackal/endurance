"""Tests for the placeholder satellite-ops MCP server."""

from starlette.testclient import TestClient

from server import SERVER_NAME, build_server


def test_server_is_named_satellite_ops() -> None:
    assert build_server().name == SERVER_NAME == "satellite-ops"


async def test_placeholder_exposes_no_tools() -> None:
    assert await build_server().list_tools() == []


def test_health_route_answers_ok() -> None:
    app = build_server().streamable_http_app()

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
