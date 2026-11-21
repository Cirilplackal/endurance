"""The `audit_events` table: every agent step, tool call, decision, state change and error.

See docs/contracts.md, section 4.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, enum_column
from app.schemas.audit import AuditKind


class AuditEvent(Base):
    """One thing that happened to a mission. Rows are only ever added."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_mission_id_id", "mission_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mission_id: Mapped[int] = mapped_column(ForeignKey("missions.id", ondelete="CASCADE"))
    kind: Mapped[AuditKind] = mapped_column(enum_column(AuditKind, "audit_kind"))
    actor: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(String(1000))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    # When the event happened, as the recorder saw it; not when the row was written.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
