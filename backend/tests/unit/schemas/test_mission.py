"""Tests for the MissionSpec schema."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.mission import MissionSpec, SensorType
from tests.factories import VALID_MISSION_SPEC_JSON


def _spec(**overrides: Any) -> dict[str, Any]:
    """A valid MissionSpec payload with `overrides` applied."""
    payload: dict[str, Any] = {
        "objective": "Check fires.",
        "region_bbox": [0, 0, 1, 1],
        "required_capabilities": ["thermal"],
    }
    return payload | overrides


def test_valid_spec_parses_with_typed_capabilities() -> None:
    spec = MissionSpec.model_validate_json(VALID_MISSION_SPEC_JSON)

    assert spec.region_bbox == (-119.0, 34.0, -118.0, 35.0)
    assert spec.required_capabilities == [SensorType.THERMAL, SensorType.OPTICAL]
    assert spec.priority == "high"


def test_priority_defaults_to_normal() -> None:
    assert MissionSpec.model_validate(_spec()).priority == "normal"


def test_unknown_capability_rejected() -> None:
    with pytest.raises(ValidationError):
        MissionSpec.model_validate(_spec(required_capabilities=["lidar"]))


def test_empty_capabilities_rejected() -> None:
    with pytest.raises(ValidationError):
        MissionSpec.model_validate(_spec(required_capabilities=[]))


def test_bbox_with_three_values_rejected() -> None:
    with pytest.raises(ValidationError):
        MissionSpec.model_validate(_spec(region_bbox=[0, 0, 1]))


@pytest.mark.parametrize(
    "bbox",
    [[-181, 0, 1, 1], [0, 0, 181, 1], [0, -91, 1, 1], [0, 0, 1, 91]],
)
def test_bbox_outside_earth_rejected(bbox: list[float]) -> None:
    with pytest.raises(ValidationError):
        MissionSpec.model_validate(_spec(region_bbox=bbox))


def test_bbox_with_south_above_north_rejected() -> None:
    with pytest.raises(ValidationError):
        MissionSpec.model_validate(_spec(region_bbox=[0, 5, 1, 4]))


def test_bbox_crossing_antimeridian_accepted() -> None:
    spec = MissionSpec.model_validate(_spec(region_bbox=[170, -10, -170, 10]))

    assert spec.region_bbox[0] > spec.region_bbox[2]
