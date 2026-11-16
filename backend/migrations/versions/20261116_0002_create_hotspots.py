"""Create the hotspots table.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HOTSPOT_SOURCES = ("firms", "synthetic")


def upgrade() -> None:
    """Apply the change."""
    op.create_table(
        "hotspots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("brightness_k", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                *HOTSPOT_SOURCES,
                name="hotspot_source",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.CheckConstraint("lat BETWEEN -90 AND 90", name=op.f("ck_hotspots_lat_range")),
        sa.CheckConstraint("lon BETWEEN -180 AND 180", name=op.f("ck_hotspots_lon_range")),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name=op.f("ck_hotspots_confidence_range")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hotspots")),
        sa.UniqueConstraint(
            "source", "lat", "lon", "detected_at", name=op.f("uq_hotspots_detection")
        ),
    )


def downgrade() -> None:
    """Revert the change."""
    op.drop_table("hotspots")
