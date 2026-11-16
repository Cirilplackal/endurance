"""The `missions` table: an operator's objective, its plan and where it is in its lifecycle.

See docs/contracts.md, section 4.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, enum_column
from app.schemas.mission import MissionStatus


class Mission(Base):
    """One mission. The JSON columns hold the validated agent schemas as plain JSON."""

    __tablename__ = "missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[MissionStatus] = mapped_column(
        enum_column(MissionStatus, "mission_status"),
        server_default=MissionStatus.DRAFT.value,
    )
    # Operator input, kept apart from `spec` because the spec only exists after the commander
    # runs. [west, south, east, north] in degrees.
    region_bbox: Mapped[list[float]] = mapped_column(JSONB)
    priority: Mapped[str] = mapped_column(Text, server_default="normal")

    # MissionSpec, MissionPlan, SafetyReport and the report, each null until its step has run.
    spec: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    safety: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Why the mission failed; null unless its status is failed.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
