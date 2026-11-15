"""Create the satellites table.

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SENSOR_TYPES = ("optical", "radar", "thermal", "weather")
SATELLITE_STATUSES = ("available", "tasked", "offline")


def upgrade() -> None:
    """Apply the change."""
    op.create_table(
        "satellites",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("callsign", sa.String(length=10), nullable=False),
        sa.Column("capability", sa.String(length=50), nullable=False),
        sa.Column(
            "sensor_type",
            sa.Enum(*SENSOR_TYPES, name="sensor_type", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                *SATELLITE_STATUSES,
                name="satellite_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="available",
            nullable=False,
        ),
        sa.Column("inclination_deg", sa.Float(), nullable=False),
        sa.Column("raan_deg", sa.Float(), nullable=False),
        sa.Column("period_min", sa.Float(), nullable=False),
        sa.Column("phase_rad", sa.Float(), nullable=False),
        sa.Column("altitude_km", sa.Float(), nullable=False),
        sa.Column("footprint_radius_deg", sa.Float(), nullable=False),
        sa.Column("battery_pct", sa.Float(), server_default="100", nullable=False),
        sa.Column("storage_pct", sa.Float(), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "battery_pct BETWEEN 0 AND 100", name=op.f("ck_satellites_battery_pct_range")
        ),
        sa.CheckConstraint(
            "storage_pct BETWEEN 0 AND 100", name=op.f("ck_satellites_storage_pct_range")
        ),
        sa.CheckConstraint("period_min > 0", name=op.f("ck_satellites_period_min_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_satellites")),
        sa.UniqueConstraint("callsign", name=op.f("uq_satellites_callsign")),
        sa.UniqueConstraint("name", name=op.f("uq_satellites_name")),
    )


def downgrade() -> None:
    """Revert the change."""
    op.drop_table("satellites")
