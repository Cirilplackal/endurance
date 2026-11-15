"""Unit tests for GET /health, with the database and Ollama faked."""

from collections.abc import Iterator
from contextlib import contextmanager

import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.db import get_engine
from app.core.http import get_http_client
from app.main import create_app
from tests.factories import FakeEngine, ollama_transport


@contextmanager
def _client(db_reachable: bool, ollama_running: bool) -> Iterator[TestClient]:
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_engine] = lambda: FakeEngine(db_reachable)
    app.dependency_overrides[get_http_client] = lambda: httpx.AsyncClient(
        transport=ollama_transport(ollama_running)
    )
    with TestClient(app) as client:
        yield client


def test_health_ok_when_database_and_ollama_are_up() -> None:
    with _client(db_reachable=True, ollama_running=True) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"db": "ok", "ollama": "ok"}


def test_health_reports_ollama_down_and_still_answers() -> None:
    with _client(db_reachable=True, ollama_running=False) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"db": "ok", "ollama": "down"}


def test_health_reports_database_down_and_still_answers() -> None:
    with _client(db_reachable=False, ollama_running=True) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"db": "down", "ollama": "ok"}
