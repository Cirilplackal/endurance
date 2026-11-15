"""The `satellites` table: one simulated satellite with its orbit and resources.

See docs/contracts.md, section 4.
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.schemas.mission import SensorType
from app.schemas.satellite import SatelliteStatus


def _enum_column(enum_cls: type[StrEnum], name: str) -> Enum:
    """Store a StrEnum by value as VARCHAR with a CHECK, so new values need no ALTER TYPE."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Satellite(Base):
    """A simulated satellite: identity, circular-orbit elements and resource levels."""

    __tablename__ = "satellites"
    __table_args__ = (
        CheckConstraint("battery_pct BETWEEN 0 AND 100", name="battery_pct_range"),
        CheckConstraint("storage_pct BETWEEN 0 AND 100", name="storage_pct_range"),
        CheckConstraint("period_min > 0", name="period_min_positive"),
    )

    # Fleet IDs are fixed by the contract (1-4), so they are never auto-generated.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    callsign: Mapped[str] = mapped_column(String(10), unique=True)
    capability: Mapped[str] = mapped_column(String(50))
    sensor_type: Mapped[SensorType] = mapped_column(_enum_column(SensorType, "sensor_type"))
    status: Mapped[SatelliteStatus] = mapped_column(
        _enum_column(SatelliteStatus, "satellite_status"),
        server_default=SatelliteStatus.AVAILABLE.value,
    )

    # Orbital elements: degrees, degrees, minutes, radians, kilometres.
    inclination_deg: Mapped[float] = mapped_column(Float)
    raan_deg: Mapped[float] = mapped_column(Float)
    period_min: Mapped[float] = mapped_column(Float)
    phase_rad: Mapped[float] = mapped_column(Float)
    altitude_km: Mapped[float] = mapped_column(Float)
    # Angular radius of the sensor footprint on the ground, in degrees.
    footprint_radius_deg: Mapped[float] = mapped_column(Float)

    # Resources in percent, 0-100.
    battery_pct: Mapped[float] = mapped_column(Float, server_default="100")
    storage_pct: Mapped[float] = mapped_column(Float, server_default="0")

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
