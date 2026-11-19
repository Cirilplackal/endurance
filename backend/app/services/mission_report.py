"""Loads what a mission report needs from storage: its captures and the satellites' callsigns."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.report import ReportRecords
from app.models import Satellite
from app.services.observations import list_mission_observations


async def load_report_records(
    sessions: async_sessionmaker[AsyncSession], mission_id: int
) -> ReportRecords:
    """The stored captures of `mission_id` in time order, and every satellite's callsign.

    Opens its own short session, so the report step holds no transaction while the model writes.
    """
    async with sessions() as session:
        observations = await list_mission_observations(session, mission_id)
        rows = await session.execute(select(Satellite.id, Satellite.callsign))
        callsigns = {row.id: row.callsign for row in rows}
        return ReportRecords(observations=observations, callsigns=callsigns)
