"""Shared mission runner and event channel, created once at startup."""

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.audit import AuditLog
from app.services.mission_events import MissionEvents
from app.services.mission_runner import MissionRunner


def get_mission_runner(request: Request) -> MissionRunner:
    """FastAPI dependency: the mission runner created at startup."""
    runner: MissionRunner = request.app.state.mission_runner
    return runner


def get_mission_events(request: Request) -> MissionEvents:
    """FastAPI dependency: the in-process event channel created at startup."""
    events: MissionEvents = request.app.state.mission_events
    return events


def get_audit_log(request: Request) -> AuditLog | None:
    """FastAPI dependency: the audit log created at startup, if the app has one."""
    audit: AuditLog | None = getattr(request.app.state, "audit_log", None)
    return audit


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """FastAPI dependency: the session factory, for a stream that must not hold a session open."""
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    return factory
