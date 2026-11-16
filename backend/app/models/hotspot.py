"""The `hotspots` table: wildfire detections from FIRMS or the synthetic fallback.

See docs/contracts.md, section 4.
"""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, enum_column
from app.schemas.hotspot import HotspotSource


class Hotspot(Base):
    """One detected fire. Unique per source, position and detection time."""

    __tablename__ = "hotspots"
    __table_args__ = (
        UniqueConstraint("source", "lat", "lon", "detected_at", name="uq_hotspots_detection"),
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lon BETWEEN -180 AND 180", name="lon_range"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Degrees.
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    # Brightness temperature, in kelvin.
    brightness_k: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[HotspotSource] = mapped_column(enum_column(HotspotSource, "hotspot_source"))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    simulated: Mapped[bool] = mapped_column(Boolean)
