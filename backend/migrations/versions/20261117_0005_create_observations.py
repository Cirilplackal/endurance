"""Create the observations table.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SENSOR_TYPES = ("optical", "radar", "thermal", "weather")


def upgrade() -> None:
    """Apply the change."""
    op.create_table(
        "observations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mission_id", sa.Integer(), nullable=False),
        sa.Column("satellite_id", sa.Integer(), nullable=False),
        sa.Column(
            "sensor_type",
            sa.Enum(
                *SENSOR_TYPES,
                name="sensor_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("hotspot_id", sa.Integer(), nullable=False),
        sa.Column("captured_at_min", sa.Float(), nullable=False),
        sa.Column("footprint_lat", sa.Float(), nullable=False),
        sa.Column("footprint_lon", sa.Float(), nullable=False),
        sa.Column("reading", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("data_size_mb", sa.Float(), nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence BETWEEN 0 AND 1", name=op.f("ck_observations_confidence_range")
        ),
        sa.CheckConstraint("simulated", name=op.f("ck_observations_always_simulated")),
        sa.ForeignKeyConstraint(
            ["mission_id"],
            ["missions.id"],
            name=op.f("fk_observations_mission_id_missions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["satellite_id"],
            ["satellites.id"],
            name=op.f("fk_observations_satellite_id_satellites"),
        ),
        sa.ForeignKeyConstraint(
            ["hotspot_id"], ["hotspots.id"], name=op.f("fk_observations_hotspot_id_hotspots")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
        sa.UniqueConstraint(
            "mission_id",
            "satellite_id",
            "hotspot_id",
            "captured_at_min",
            name=op.f("uq_observations_mission_id"),
        ),
    )
    op.create_index(op.f("ix_observations_mission_id"), "observations", ["mission_id"])


def downgrade() -> None:
    """Revert the change."""
    op.drop_index(op.f("ix_observations_mission_id"), table_name="observations")
    op.drop_table("observations")
