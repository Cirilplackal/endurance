"""Simulated observations: check a capture is possible, then produce its reading.

In Sprint 3 this is a preview: nothing is saved and no battery or storage is charged.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import Hotspot, Satellite
from app.schemas.observation import ObservationPreview, ObservationRequest
from app.schemas.satellite import SatelliteStatus
from app.services.fleet import to_state
from app.simulation.constants import MIN_BATTERY_PCT
from app.simulation.engine import GroundPoint, angular_distance_deg, can_capture, position
from app.simulation.observation import simulate_reading

CONFLICT = 409


def _refusal(satellite: Satellite) -> str | None:
    """Return why `satellite` cannot capture, or None if it can."""
    if satellite.status == SatelliteStatus.OFFLINE:
        return f"{satellite.callsign} is offline."
    if not can_capture(to_state(satellite)):
        if satellite.storage_pct >= 100:
            return f"{satellite.callsign} cannot capture: onboard storage is full."
        return (
            f"{satellite.callsign} cannot capture: battery {satellite.battery_pct:.0f}% is not "
            f"above the {MIN_BATTERY_PCT:.0f}% limit."
        )
    return None


async def preview_observation(
    session: AsyncSession, request: ObservationRequest
) -> ObservationPreview:
    """Return the simulated capture, or raise `NotFoundError` or a 409 `AppError` if refused."""
    # 1. Both records must exist.
    satellite = await session.get(Satellite, request.satellite_id)
    if satellite is None:
        raise NotFoundError(f"Satellite {request.satellite_id} does not exist.")
    hotspot = await session.get(Hotspot, request.hotspot_id)
    if hotspot is None:
        raise NotFoundError(f"Hotspot {request.hotspot_id} does not exist.")

    # 2. The satellite must be able to capture.
    reason = _refusal(satellite)
    if reason is not None:
        raise AppError("satellite_cannot_capture", reason, CONFLICT)

    # 3. The hotspot must be inside the footprint at the capture time.
    state = to_state(satellite)
    here = position(state, request.at_min)
    distance = angular_distance_deg(here, GroundPoint(hotspot.lat, hotspot.lon))
    if distance > state.footprint_radius_deg:
        raise AppError(
            "hotspot_not_in_footprint",
            f"Hotspot {hotspot.id} is {distance:.1f} degrees from {satellite.callsign} at sim "
            f"minute {request.at_min:.1f}; the footprint radius is "
            f"{state.footprint_radius_deg:g} degrees. Use find_passes to pick a time.",
            CONFLICT,
        )

    # 4. Produce the deterministic reading.
    result = simulate_reading(
        satellite.sensor_type.value,
        satellite.id,
        hotspot.id,
        hotspot.brightness_k,
        hotspot.confidence,
        request.at_min,
    )
    return ObservationPreview(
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
