"""Unit tests for GET /sim/clock: it needs no database, only the sim clock."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.sim_clock import get_sim_clock
from app.main import create_app
from app.simulation.clock import SimClock
from app.simulation.constants import SIM_EPOCH


def _client(speed: float, real_now: datetime) -> TestClient:
    app = create_app(Settings(_env_file=None))
    clock = SimClock(speed, now=lambda: real_now)
    app.dependency_overrides[get_sim_clock] = lambda: clock
    return TestClient(app)


def test_sim_clock_returns_time_speed_and_epoch() -> None:
    real_now = SIM_EPOCH + timedelta(seconds=120)

    with _client(speed=5.0, real_now=real_now) as client:
        response = client.get("/sim/clock")

    assert response.status_code == 200
    body = response.json()
    assert body["sim_time_min"] == 600.0
    assert body["speed"] == 5.0
    assert datetime.fromisoformat(body["epoch"]) == SIM_EPOCH
    assert body["epoch"].endswith("Z") or body["epoch"].endswith("+00:00")


def test_sim_clock_is_labelled_simulated() -> None:
    with _client(speed=1.0, real_now=datetime(2026, 1, 1, tzinfo=UTC)) as client:
        body = client.get("/sim/clock").json()

    assert body["simulated"] is True
    assert body["sim_time_min"] == 0.0


def test_sim_clock_appears_in_openapi_schema() -> None:
    paths = create_app(Settings(_env_file=None)).openapi()["paths"]

    assert "get" in paths["/sim/clock"]
