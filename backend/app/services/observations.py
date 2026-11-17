"""Simulated observations: check a capture is possible, produce its reading, and store it.

With a mission the capture is stored and the satellite is charged (battery and storage, after
recharging since its previous capture); without one it is only a preview. Storing is idempotent:
the same mission, satellite, hotspot and time give one row and one charge, however often it runs.
"""

from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import Hotspot, Mission, Observation, Satellite
from app.schemas.mission import MissionStatus
from app.schemas.observation import ObservationRead, ObservationRequest, ObservationResult
from app.schemas.satellite import SatelliteStatus
from app.services.fleet import to_state
from app.simulation.constants import CAPTURE_COOLDOWN_MIN, MIN_BATTERY_PCT
from app.simulation.engine import (
    GroundPoint,
    SatelliteState,
    angular_distance_deg,
    apply_capture,
    can_capture,
    position,
    recharge,
)
from app.simulation.observation import simulate_reading

if TYPE_CHECKING:
    # Imported for type checking only: mission_events reads captures from this module.
    from app.services.mission_events import MissionEvents

CONFLICT = 409


def _refusal(satellite: Satellite, state: SatelliteState) -> str | None:
    """Return why `satellite`, in `state`, cannot capture, or None if it can."""
    if satellite.status == SatelliteStatus.OFFLINE:
        return f"{satellite.callsign} is offline."
    if not can_capture(state):
        if state.storage_pct >= 100:
            return f"{satellite.callsign} cannot capture: onboard storage is full."
        return (
            f"{satellite.callsign} cannot capture: battery {state.battery_pct:.0f}% is not "
            f"above the {MIN_BATTERY_PCT:.0f}% limit."
        )
    return None


def _to_result(
    request: ObservationRequest, satellite: Satellite, hotspot: Hotspot, here: GroundPoint
) -> ObservationResult:
    """The result for a capture, as a preview: the reading is derived, nothing is stored."""
    result = simulate_reading(
        satellite.sensor_type.value,
        satellite.id,
        hotspot.id,
        hotspot.brightness_k,
        hotspot.confidence,
        request.at_min,
    )
    return ObservationResult(
        mission_id=request.mission_id,
        satellite_id=satellite.id,
        sensor_type=satellite.sensor_type,
        hotspot_id=hotspot.id,
        captured_at_min=request.at_min,
        footprint_lat=here.lat_deg,
        footprint_lon=here.lon_deg,
        reading=result.reading,
        confidence=result.confidence,
        data_size_mb=result.data_size_mb,
    )


def _stored_result(observation: Observation) -> ObservationResult:
    """The result for a capture that is already stored."""
    return ObservationResult(
        mission_id=observation.mission_id,
        observation_id=observation.id,
        satellite_id=observation.satellite_id,
        sensor_type=observation.sensor_type,
        hotspot_id=observation.hotspot_id,
        captured_at_min=observation.captured_at_min,
        footprint_lat=observation.footprint_lat,
        footprint_lon=observation.footprint_lon,
        reading=observation.reading,
        confidence=observation.confidence,
        data_size_mb=observation.data_size_mb,
        persisted=True,
    )


def _check_footprint(
    satellite: Satellite, hotspot: Hotspot, state: SatelliteState, at_min: float
) -> GroundPoint:
    """Return the satellite's ground position, or raise a 409 if the hotspot is out of view."""
    here = position(state, at_min)
    distance = angular_distance_deg(here, GroundPoint(hotspot.lat, hotspot.lon))
    if distance > state.footprint_radius_deg:
        raise AppError(
            "hotspot_not_in_footprint",
            f"Hotspot {hotspot.id} is {distance:.1f} degrees from {satellite.callsign} at sim "
            f"minute {at_min:.1f}; the footprint radius is "
            f"{state.footprint_radius_deg:g} degrees. Use find_passes to pick a time.",
            CONFLICT,
        )
    return here


async def _get_records(
    session: AsyncSession, request: ObservationRequest, lock: bool
) -> tuple[Satellite, Hotspot]:
    """Load the satellite and the hotspot, or raise `NotFoundError`; `lock` locks the satellite."""
    # The row may have been changed by another session, so skip any cached copy.
    statement = (
        select(Satellite)
        .where(Satellite.id == request.satellite_id)
        .execution_options(populate_existing=True)
    )
    result = await session.execute(statement.with_for_update() if lock else statement)
    satellite = result.scalar_one_or_none()
    if satellite is None:
        raise NotFoundError(f"Satellite {request.satellite_id} does not exist.")
    hotspot = await session.get(Hotspot, request.hotspot_id)
    if hotspot is None:
        raise NotFoundError(f"Hotspot {request.hotspot_id} does not exist.")
    return satellite, hotspot


async def preview_observation(
    session: AsyncSession, request: ObservationRequest
) -> ObservationResult:
    """Return the simulated capture without storing it, or raise a 404 or 409 `AppError`."""
    satellite, hotspot = await _get_records(session, request, lock=False)
    state = to_state(satellite)
    reason = _refusal(satellite, state)
    if reason is not None:
        raise AppError("satellite_cannot_capture", reason, CONFLICT)
    here = _check_footprint(satellite, hotspot, state, request.at_min)
    return _to_result(request, satellite, hotspot, here)


async def _find_stored(session: AsyncSession, request: ObservationRequest) -> Observation | None:
    """The stored capture for this mission, satellite, hotspot and time, if there is one."""
    result = await session.execute(
        select(Observation).where(
            Observation.mission_id == request.mission_id,
            Observation.satellite_id == request.satellite_id,
            Observation.hotspot_id == request.hotspot_id,
            Observation.captured_at_min == request.at_min,
        )
    )
    return result.scalar_one_or_none()


async def _state_at_capture(
    session: AsyncSession, satellite: Satellite, at_min: float
) -> SatelliteState:
    """The satellite's state at `at_min`: stored levels plus the recharge since its last capture.

    The stored levels are those left by its previous capture, and the satellite recharges between
    captures, not before its first one (the same assumption the safety check makes).
    """
    result = await session.execute(
        select(func.max(Observation.captured_at_min)).where(
            Observation.satellite_id == satellite.id, Observation.captured_at_min <= at_min
        )
    )
    previous = result.scalar_one()
    state = to_state(satellite)
    return state if previous is None else recharge(state, at_min - previous)


async def _check_cooldown(
    session: AsyncSession, satellite: Satellite, request: ObservationRequest
) -> None:
    """Raise a 409 if this satellite captured this hotspot less than the cooldown ago or after."""
    result = await session.execute(
        select(func.count()).where(
            Observation.satellite_id == request.satellite_id,
            Observation.hotspot_id == request.hotspot_id,
            func.abs(Observation.captured_at_min - request.at_min) < CAPTURE_COOLDOWN_MIN,
        )
    )
    if result.scalar_one():
        raise AppError(
            "capture_cooldown",
            f"{satellite.callsign} captured hotspot {request.hotspot_id} less than "
            f"{CAPTURE_COOLDOWN_MIN:g} minutes from sim minute {request.at_min:.1f}; "
            "wait for the cooldown to pass.",
            CONFLICT,
        )


async def record_observation(
    session: AsyncSession, request: ObservationRequest, events: MissionEvents | None = None
) -> ObservationResult:
    """Store the capture and charge the satellite, once; the same capture again returns the row.

    Raises `NotFoundError` for an unknown mission, satellite or hotspot, and a 409 `AppError` if
    the mission is not executing, the satellite cannot capture, the hotspot is out of view or
    the satellite captured it too recently.
    """
    assert request.mission_id is not None
    try:
        return await _record(session, request, events)
    except AppError:
        # A refused capture must not leave the satellite row locked by an open transaction.
        await session.rollback()
        raise


async def _record(
    session: AsyncSession, request: ObservationRequest, events: MissionEvents | None
) -> ObservationResult:
    """The body of `record_observation`; the caller rolls back if this raises."""
    # 1. The mission must exist.
    mission = await session.get(Mission, request.mission_id)
    if mission is None:
        raise NotFoundError(f"Mission {request.mission_id} does not exist.")

    # 2. A capture that is already stored is returned as it is, and charged no second time,
    # whatever the mission or the satellite is doing now.
    stored = await _find_stored(session, request)
    if stored is not None:
        return _stored_result(stored)

    # 3. A new capture needs an executing mission: only an approved plan may capture.
    if mission.status != MissionStatus.EXECUTING:
        raise AppError(
            "mission_not_executing",
            f"Mission {mission.id} is {mission.status.value}; only an executing mission can "
            "store captures.",
            CONFLICT,
        )

    # 4. Lock the satellite so two captures cannot read the same levels, then look again: another
    # request may have stored this capture while this one waited for the lock.
    satellite, hotspot = await _get_records(session, request, lock=True)
    stored = await _find_stored(session, request)
    if stored is not None:
        return _stored_result(stored)

    # 5. The satellite, as it is at the capture time, must be able to capture.
    state = await _state_at_capture(session, satellite, request.at_min)
    reason = _refusal(satellite, state)
    if reason is not None:
        raise AppError("satellite_cannot_capture", reason, CONFLICT)
    await _check_cooldown(session, satellite, request)
    here = _check_footprint(satellite, hotspot, state, request.at_min)

    # 6. Store the capture and the new levels together.
    result = _to_result(request, satellite, hotspot, here)
    observation = Observation(
        mission_id=mission.id,
        satellite_id=satellite.id,
        sensor_type=satellite.sensor_type,
        hotspot_id=hotspot.id,
        captured_at_min=request.at_min,
        footprint_lat=here.lat_deg,
        footprint_lon=here.lon_deg,
        reading=result.reading,
        confidence=result.confidence,
        data_size_mb=result.data_size_mb,
    )
    session.add(observation)
    charged = apply_capture(state)
    satellite.battery_pct = charged.battery_pct
    satellite.storage_pct = charged.storage_pct
    # The satellite lock is held until here, so no other request can store this capture first.
    await session.commit()
    if events is not None:
        # After the commit, so a client that reads the database on connect already sees it.
        read = _read_model(observation, satellite, hotspot)
        events.publish(mission.id, "capture", {"observation": read.model_dump(mode="json")})
    return result.model_copy(update={"observation_id": observation.id, "persisted": True})


def _read_model(
    observation: Observation, satellite: Satellite, hotspot: Hotspot
) -> ObservationRead:
    """A stored capture with its satellite callsign and hotspot position."""
    return ObservationRead(
        id=observation.id,
        mission_id=observation.mission_id,
        satellite_id=observation.satellite_id,
        callsign=satellite.callsign,
        sensor_type=observation.sensor_type,
        hotspot_id=observation.hotspot_id,
        hotspot_lat=hotspot.lat,
        hotspot_lon=hotspot.lon,
        captured_at_min=observation.captured_at_min,
        footprint_lat=observation.footprint_lat,
        footprint_lon=observation.footprint_lon,
        reading=observation.reading,
        confidence=observation.confidence,
        data_size_mb=observation.data_size_mb,
        created_at=observation.created_at,
    )


async def list_mission_observations(
    session: AsyncSession, mission_id: int
) -> list[ObservationRead]:
    """The mission's stored captures in time order, with callsigns and hotspot positions.

    Does not check that the mission exists; an unknown mission simply has none.
    """
    rows = await session.execute(
        select(Observation, Satellite, Hotspot)
        .join(Satellite, Satellite.id == Observation.satellite_id)
        .join(Hotspot, Hotspot.id == Observation.hotspot_id)
        .where(Observation.mission_id == mission_id)
        .order_by(Observation.captured_at_min, Observation.id)
        .execution_options(populate_existing=True)
    )
    return [_read_model(obs, sat, spot) for obs, sat, spot in rows.all()]
