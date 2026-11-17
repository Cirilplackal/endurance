"""Tests for the commander's parse step."""

import httpx
import pytest

from app.agents.commander import parse_objective
from app.orchestration.errors import MissionFailedError
from app.schemas.mission import SensorType
from tests.factories import FakeProvider

BBOX = (-123.5, 38.5, -120.5, 41.5)


def capabilities(*names: str) -> str:
    return '{"required_capabilities": [' + ", ".join(f'"{n}"' for n in names) + "]}"


async def test_the_model_chooses_the_sensors() -> None:
    provider = FakeProvider(capabilities("thermal", "optical"))

    spec = await parse_objective(provider, "Watch the fire.", BBOX, "high")

    assert spec.required_capabilities == [SensorType.THERMAL, SensorType.OPTICAL]
    assert len(provider.calls) == 1


async def test_the_objective_region_and_priority_come_from_the_operator() -> None:
    # A model that also writes a region and a priority has them ignored.
    reply = (
        '{"required_capabilities": ["thermal"], "region_bbox": [0, 0, 1, 1], "priority": "low",'
        ' "objective": "Something else."}'
    )

    spec = await parse_objective(FakeProvider(reply), "Watch the fire.", BBOX, "high")

    assert spec.objective == "Watch the fire."
    assert spec.region_bbox == BBOX
    assert spec.priority == "high"


async def test_a_sensor_named_twice_is_kept_once() -> None:
    reply = capabilities("thermal", "optical", "thermal")

    spec = await parse_objective(FakeProvider(reply), "Watch the fire.", BBOX, "normal")

    assert spec.required_capabilities == [SensorType.THERMAL, SensorType.OPTICAL]


@pytest.mark.parametrize(
    "bad", ["not json", '{"required_capabilities": []}', capabilities("sonar")], ids=str
)
async def test_a_bad_reply_gets_one_retry_that_states_the_problem(bad: str) -> None:
    provider = FakeProvider(bad, capabilities("thermal"))

    spec = await parse_objective(provider, "Watch the fire.", BBOX, "normal")

    assert spec.required_capabilities == [SensorType.THERMAL]
    assert len(provider.calls) == 2
    assert "Your previous reply was rejected" in provider.calls[1][1]


async def test_two_bad_replies_fail_the_mission_with_a_reason() -> None:
    provider = FakeProvider("not json", "still not json")

    with pytest.raises(MissionFailedError, match="could not work out which sensors"):
        await parse_objective(provider, "Watch the fire.", BBOX, "normal")

    assert len(provider.calls) == 2


async def test_an_unreachable_model_fails_the_mission_without_a_retry() -> None:
    provider = FakeProvider(httpx.ConnectError("refused"))

    with pytest.raises(MissionFailedError, match="language model could not be reached"):
        await parse_objective(provider, "Watch the fire.", BBOX, "normal")

    assert len(provider.calls) == 1
