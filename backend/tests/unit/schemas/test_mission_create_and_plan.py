"""Tests for MissionCreate, MissionRead and the plan and safety schemas."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.mission import (
    Assignment,
    MissionCreate,
    MissionPlan,
    MissionRead,
    MissionSpec,
    MissionStatus,
    SafetyIssue,
    SafetyReport,
)

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


def _create(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "objective": "Check the fire near Redding.",
        "region_bbox": [-123.5, 38.5, -120.5, 41.5],
    }
    return payload | overrides


def _plan() -> MissionPlan:
    return MissionPlan(
        assignments=[
            Assignment(satellite_id=3, hotspot_id=7, start_min=27609423.5, reason="Thermal pass."),
            Assignment(satellite_id=1, hotspot_id=7, start_min=27609500.0, reason="Optical pass."),
        ],
        summary="Two passes over one fire.",
        planner="greedy_fallback",
    )


def _safety() -> SafetyReport:
    return SafetyReport(
        passed=False,
        issues=[
            SafetyIssue(code="low_battery", assignment_index=1, detail="Battery 8% is too low."),
            SafetyIssue(code="no_pass", assignment_index=0, detail="No pass at that time."),
        ],
    )


class TestMissionCreate:
    def test_valid_request_parses_with_priority_defaulting_to_normal(self) -> None:
        mission = MissionCreate.model_validate(_create())

        assert mission.objective == "Check the fire near Redding."
        assert mission.region_bbox == (-123.5, 38.5, -120.5, 41.5)
        assert mission.priority == "normal"

    @pytest.mark.parametrize("priority", ["low", "normal", "high"])
    def test_operator_can_set_priority(self, priority: str) -> None:
        assert MissionCreate.model_validate(_create(priority=priority)).priority == priority

    def test_unknown_priority_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MissionCreate.model_validate(_create(priority="urgent"))

    def test_empty_objective_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MissionCreate.model_validate(_create(objective=""))

    @pytest.mark.parametrize("objective", ["   ", "\n\t "])
    def test_blank_objective_is_rejected(self, objective: str) -> None:
        with pytest.raises(ValidationError):
            MissionCreate.model_validate(_create(objective=objective))

    def test_objective_is_trimmed(self) -> None:
        assert MissionCreate.model_validate(_create(objective="  Watch Alberta.  ")).objective == (
            "Watch Alberta."
        )

    def test_overlong_objective_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MissionCreate.model_validate(_create(objective="x" * 2001))

    @pytest.mark.parametrize(
        "bbox",
        [
            [-181, 0, 1, 1],
            [0, 0, 181, 1],
            [0, -91, 1, 1],
            [0, 0, 1, 91],
            [0, 5, 1, 4],
            [0, 4, 1, 4],
            [0, 0, 1],
            [0, 0, 1, 1, 2],
        ],
    )
    def test_invalid_bounding_box_is_rejected(self, bbox: list[float]) -> None:
        with pytest.raises(ValidationError):
            MissionCreate.model_validate(_create(region_bbox=bbox))

    def test_bounding_box_across_the_antimeridian_is_accepted(self) -> None:
        mission = MissionCreate.model_validate(_create(region_bbox=[170, -20, -170, 0]))

        assert mission.region_bbox == (170, -20, -170, 0)

    def test_missing_fields_are_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MissionCreate.model_validate({"objective": "x"})


class TestPlanAndSafety:
    def test_plan_survives_a_json_round_trip(self) -> None:
        plan = _plan()

        again = MissionPlan.model_validate(plan.model_dump(mode="json"))

        assert again == plan

    def test_safety_report_survives_a_json_round_trip(self) -> None:
        report = _safety()

        again = SafetyReport.model_validate(report.model_dump(mode="json"))

        assert again == report

    def test_unknown_planner_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MissionPlan(assignments=[], summary="x", planner="magic")

    def test_an_empty_plan_is_valid(self) -> None:
        plan = MissionPlan(assignments=[], summary="Nothing to do.", planner="llm")

        assert plan.assignments == []

    @pytest.mark.parametrize(
        "code",
        ["capability_mismatch", "low_battery", "storage_full", "satellite_unavailable", "no_pass"],
    )
    def test_every_safety_code_is_accepted(self, code: str) -> None:
        issue = SafetyIssue(code=code, assignment_index=0, detail="x")

        assert issue.code == code

    def test_unknown_safety_code_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            SafetyIssue(code="on_fire", assignment_index=0, detail="x")

    def test_negative_assignment_index_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            SafetyIssue(code="no_pass", assignment_index=-1, detail="x")

    def test_assignment_ids_must_be_positive(self) -> None:
        with pytest.raises(ValidationError):
            Assignment(satellite_id=0, hotspot_id=1, start_min=1.0, reason="x")


class TestMissionRead:
    def _row(self, **overrides: Any) -> dict[str, Any]:
        row: dict[str, Any] = {
            "id": 1,
            "objective": "Check the fire.",
            "status": "draft",
            "region_bbox": [-123.5, 38.5, -120.5, 41.5],
            "priority": "normal",
            "spec": None,
            "plan": None,
            "safety": None,
            "report": None,
            "decision_note": None,
            "error": None,
            "created_at": NOW,
            "updated_at": NOW,
        }
        return row | overrides

    def test_a_fresh_mission_has_no_spec_plan_or_safety_yet(self) -> None:
        mission = MissionRead.model_validate(self._row())

        assert mission.status is MissionStatus.DRAFT
        assert (mission.spec, mission.plan, mission.safety, mission.report) == (None,) * 4

    def test_every_mission_is_labelled_simulated(self) -> None:
        assert MissionRead.model_validate(self._row()).simulated is True

    def test_stored_json_is_parsed_into_typed_models(self) -> None:
        spec = MissionSpec(
            objective="x",
            region_bbox=(0, 0, 1, 1),
            required_capabilities=["thermal"],
        )
        mission = MissionRead.model_validate(
            self._row(
                status="awaiting_approval",
                spec=spec.model_dump(mode="json"),
                plan=_plan().model_dump(mode="json"),
                safety=_safety().model_dump(mode="json"),
            )
        )

        assert mission.spec == spec
        assert mission.plan == _plan()
        assert mission.safety == _safety()

    def test_a_failed_mission_carries_its_error(self) -> None:
        row = self._row(status="failed", error="RuntimeError: planner exploded")

        mission = MissionRead.model_validate(row)

        assert mission.status is MissionStatus.FAILED
        assert mission.error == "RuntimeError: planner exploded"

    def test_unknown_status_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MissionRead.model_validate(self._row(status="paused"))
