"""The `observations` table: one stored capture of a hotspot by a satellite for a mission.

See docs/contracts.md, section 4.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, enum_column
from app.schemas.mission import SensorType


class Observation(Base):
    """One capture. A mission, satellite, hotspot and time give at most one row."""

    __tablename__ = "observations"
    __table_args__ = (
        # What makes executing a plan twice safe: the second insert finds the first.
        UniqueConstraint("mission_id", "satellite_id", "hotspot_id", "captured_at_min"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint("simulated", name="always_simulated"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("missions.id", ondelete="CASCADE"), index=True
    )
    satellite_id: Mapped[int] = mapped_column(ForeignKey("satellites.id"))
    sensor_type: Mapped[SensorType] = mapped_column(enum_column(SensorType, "sensor_type"))
    hotspot_id: Mapped[int] = mapped_column(ForeignKey("hotspots.id"))
    # Sim minutes since the sim epoch.
    captured_at_min: Mapped[float] = mapped_column(Float)
    # Ground position of the satellite at capture time, in degrees.
    footprint_lat: Mapped[float] = mapped_column(Float)
    footprint_lon: Mapped[float] = mapped_column(Float)
    reading: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confidence: Mapped[float] = mapped_column(Float)
    data_size_mb: Mapped[float] = mapped_column(Float)
    simulated: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
