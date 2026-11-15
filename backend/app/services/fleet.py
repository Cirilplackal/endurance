"""Fleet queries: satellites from the database with positions from the simulation engine."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import Satellite
from app.schemas.fleet import FleetResponse, FleetSatellite, FleetSatelliteResponse, Position
from app.schemas.satellite import SatelliteRead
from app.simulation.engine import SatelliteState, position


def to_state(satellite: Satellite) -> SatelliteState:
    """Convert a table row to the engine's immutable state."""
    return SatelliteState(
        inclination_deg=satellite.inclination_deg,
        raan_deg=satellite.raan_deg,
        period_min=satellite.period_min,
        phase_rad=satellite.phase_rad,
        footprint_radius_deg=satellite.footprint_radius_deg,
        battery_pct=satellite.battery_pct,
        storage_pct=satellite.storage_pct,
    )


def locate(satellite: Satellite, t_min: float) -> FleetSatellite:
    """Return the satellite with its position at sim time `t_min` (minutes)."""
    point = position(to_state(satellite), t_min)
    return FleetSatellite(
        **SatelliteRead.model_validate(satellite).model_dump(),
        position=Position(lat_deg=point.lat_deg, lon_deg=point.lon_deg),
    )


async def list_fleet(session: AsyncSession, t_min: float) -> FleetResponse:
    """Return every satellite, ordered by ID, at sim time `t_min` (minutes)."""
    satellites = (await session.execute(select(Satellite).order_by(Satellite.id))).scalars()
    return FleetResponse(
        sim_time_min=t_min, satellites=[locate(satellite, t_min) for satellite in satellites]
    )


async def get_fleet_satellite(
    session: AsyncSession, satellite_id: int, t_min: float
) -> FleetSatelliteResponse:
    """Return one satellite at sim time `t_min` (minutes), or raise `NotFoundError`."""
    satellite = await session.get(Satellite, satellite_id)
    if satellite is None:
        raise NotFoundError(f"Satellite {satellite_id} does not exist.")
    return FleetSatelliteResponse(**locate(satellite, t_min).model_dump(), sim_time_min=t_min)
