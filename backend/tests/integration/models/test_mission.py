"""Integration tests: missions stored in Postgres, with the agent schemas in JSONB columns."""

import asyncio

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Mission
from app.schemas.mission import (
    Assignment,
    MissionCreate,
    MissionPlan,
    MissionRead,
    MissionSpec,
    MissionStatus,
    SafetyIssue,
    SafetyReport,
    SensorType,
)

BBOX = [-123.5, 38.5, -120.5, 41.5]


def _plan() -> MissionPlan:
    return MissionPlan(
        assignments=[
            Assignment(satellite_id=3, hotspot_id=7, start_min=27609423.704701, reason="Thermal."),
            Assignment(satellite_id=1, hotspot_id=7, start_min=27609500.5, reason="Optical."),
        ],
        summary="Two passes over one fire.",
        planner="greedy_fallback",
    )


def _safety() -> SafetyReport:
    return SafetyReport(
        passed=False,
        issues=[
            SafetyIssue(code="low_battery", assignment_index=1, detail="Battery 8% is too low."),
            SafetyIssue(code="no_pass", assignment_index=0, detail="No pass then."),
        ],
    )


def _spec() -> MissionSpec:
    return MissionSpec(
        objective="Check the fire near Redding.",
        region_bbox=(-123.5, 38.5, -120.5, 41.5),
        required_capabilities=[SensorType.THERMAL, SensorType.OPTICAL],
        priority="high",
    )


async def _reload(session: AsyncSession, mission_id: int) -> Mission:
    """Read the mission back from the database, not from the session cache."""
    session.expire_all()
    return (await session.execute(select(Mission).where(Mission.id == mission_id))).scalar_one()


async def test_a_new_mission_starts_as_a_draft_with_defaults(session: AsyncSession) -> None:
    session.add(Mission(objective="Watch Alberta.", region_bbox=BBOX))
    await session.commit()

    mission = (await session.execute(select(Mission))).scalar_one()

    assert mission.id == 1
    assert mission.status is MissionStatus.DRAFT
    assert mission.priority == "normal"
    assert (mission.spec, mission.plan, mission.safety, mission.report) == (None,) * 4
    assert mission.decision_note is None
    assert mission.created_at is not None
    assert mission.created_at.tzinfo is not None


async def test_mission_plan_round_trips_through_jsonb_without_loss(session: AsyncSession) -> None:
    plan = _plan()
    session.add(Mission(objective="x", region_bbox=BBOX, plan=plan.model_dump(mode="json")))
    await session.commit()

    stored = await _reload(session, 1)

    assert stored.plan is not None
    assert MissionPlan.model_validate(stored.plan) == plan


async def test_safety_report_round_trips_through_jsonb_without_loss(
    session: AsyncSession,
) -> None:
    report = _safety()
    session.add(Mission(objective="x", region_bbox=BBOX, safety=report.model_dump(mode="json")))
    await session.commit()

    stored = await _reload(session, 1)

    assert stored.safety is not None
    assert SafetyReport.model_validate(stored.safety) == report


async def test_spec_round_trips_with_its_bounding_box_as_a_tuple(session: AsyncSession) -> None:
    spec = _spec()
    session.add(Mission(objective="x", region_bbox=BBOX, spec=spec.model_dump(mode="json")))
    await session.commit()

    stored = await _reload(session, 1)

    assert stored.spec is not None
    assert MissionSpec.model_validate(stored.spec) == spec


async def test_float_precision_survives_the_round_trip(session: AsyncSession) -> None:
    precise = _plan()
    session.add(Mission(objective="x", region_bbox=BBOX, plan=precise.model_dump(mode="json")))
    await session.commit()

    stored = await _reload(session, 1)

    assert stored.plan is not None
    assert stored.plan["assignments"][0]["start_min"] == 27609423.704701


async def test_an_empty_plan_and_a_passing_report_round_trip(session: AsyncSession) -> None:
    plan = MissionPlan(assignments=[], summary="Nothing.", planner="llm")
    report = SafetyReport(passed=True, issues=[])
    session.add(
        Mission(
            objective="x",
            region_bbox=BBOX,
            plan=plan.model_dump(mode="json"),
            safety=report.model_dump(mode="json"),
        )
    )
    await session.commit()

    stored = await _reload(session, 1)

    assert stored.plan is not None and stored.safety is not None
    assert MissionPlan.model_validate(stored.plan) == plan
    assert SafetyReport.model_validate(stored.safety) == report


async def test_a_stored_mission_reads_back_as_a_typed_mission_read(session: AsyncSession) -> None:
    created = MissionCreate.model_validate(
        {"objective": "  Check Redding.  ", "region_bbox": BBOX, "priority": "high"}
    )
    session.add(
        Mission(
            objective=created.objective,
            region_bbox=list(created.region_bbox),
            priority=created.priority,
            status=MissionStatus.AWAITING_APPROVAL,
            spec=_spec().model_dump(mode="json"),
            plan=_plan().model_dump(mode="json"),
            safety=_safety().model_dump(mode="json"),
            decision_note="Looks fine.",
        )
    )
    await session.commit()

    read = MissionRead.model_validate(await _reload(session, 1))

    assert read.objective == "Check Redding."
    assert read.status is MissionStatus.AWAITING_APPROVAL
    assert read.region_bbox == (-123.5, 38.5, -120.5, 41.5)
    assert read.priority == "high"
    assert read.spec == _spec()
    assert read.plan == _plan()
    assert read.safety == _safety()
    assert read.decision_note == "Looks fine."
    assert read.simulated is True


async def test_updated_at_moves_when_a_mission_changes(session: AsyncSession) -> None:
    session.add(Mission(objective="x", region_bbox=BBOX))
    await session.commit()
    first = (await _reload(session, 1)).updated_at

    await asyncio.sleep(0.05)
    mission = await _reload(session, 1)
    mission.status = MissionStatus.PLANNING
    await session.commit()
    second = (await _reload(session, 1)).updated_at

    assert second > first


async def test_the_status_is_stored_as_plain_text(session: AsyncSession) -> None:
    session.add(Mission(objective="x", region_bbox=BBOX, status=MissionStatus.EXECUTING))
    await session.commit()

    raw = (await session.execute(text("SELECT status FROM missions"))).scalar_one()

    assert raw == "executing"
