"""Hotspots: refresh from FIRMS or the synthetic fallback, store them, and list them.

PostgreSQL holds the hotspots. FIRMS is used only when a key is set and the call works; the
app is never without hotspots because the synthetic incidents are seeded at startup.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.geospatial import firms, synthetic
from app.geospatial.bbox import Bbox
from app.models import Hotspot, Observation
from app.schemas.hotspot import HotspotCreate, HotspotRead, HotspotSource

logger = logging.getLogger(__name__)

# A region fetched from FIRMS is not fetched again for this long.
REFETCH_WINDOW = timedelta(minutes=15)
DEFAULT_LIMIT = 200
# Rows per INSERT: 9 columns each, well under asyncpg's 32767-parameter limit.
INSERT_CHUNK = 1000


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class RefreshOutcome:
    """What a refresh did: the source used, rows stored, why, and the data's retrieval time."""

    source: HotspotSource
    stored: int
    reason: str
    # When the region's data was retrieved: now, or the earlier FIRMS fetch that was reused.
    at: datetime


class HotspotService:
    """Refreshes and lists hotspots. The HTTP client and the clock are injected for tests."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        map_key: str,
        data_dir: Path,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._client = client
        self._map_key = map_key
        self._data_dir = data_dir
        self._now = now
        # When each region was last fetched from FIRMS. Kept in memory: after a restart the
        # worst case is one extra FIRMS call.
        self._fetched_at: dict[Bbox, datetime] = {}

    async def refresh(self, session: AsyncSession, bbox: Bbox) -> RefreshOutcome:
        """Store hotspots for `bbox` (degrees) from FIRMS if possible, otherwise synthetic."""
        now = self._now()

        # 1. Use FIRMS when a key is set and the region was not fetched recently.
        if self._map_key:
            last = self._fetched_at.get(bbox)
            if last is not None and now - last < REFETCH_WINDOW:
                return self._log(
                    RefreshOutcome(HotspotSource.FIRMS, 0, "fetched within 15 minutes", last)
                )
            try:
                found = await firms.fetch_hotspots(self._client, self._map_key, bbox, now)
            except firms.FirmsError as exc:
                reason = f"FIRMS unavailable ({exc}); using synthetic"
            else:
                self._fetched_at[bbox] = now
                stored = await self._upsert(session, found)
                return self._log(RefreshOutcome(HotspotSource.FIRMS, stored, "FIRMS answered", now))
        else:
            reason = "no FIRMS_MAP_KEY; using synthetic"

        # 2. Fall back to the synthetic incidents inside the region.
        incidents = synthetic.load_synthetic_hotspots(self._data_dir, now, bbox)
        stored = await self._upsert(session, incidents)
        return self._log(RefreshOutcome(HotspotSource.SYNTHETIC, stored, reason, now))

    async def list_hotspots(
        self,
        session: AsyncSession,
        bbox: Bbox | None = None,
        limit: int = DEFAULT_LIMIT,
        source: HotspotSource | None = None,
    ) -> list[HotspotRead]:
        """Return stored hotspots, strongest first; inside `bbox` and from `source` when given."""
        # The earliest capture of each hotspot, so the globe can show which fires were observed.
        first_capture = (
            select(
                Observation.hotspot_id,
                func.min(Observation.captured_at_min).label("observed_at_min"),
            )
            .group_by(Observation.hotspot_id)
            .subquery()
        )
        query = (
            select(Hotspot, first_capture.c.observed_at_min)
            .outerjoin(first_capture, first_capture.c.hotspot_id == Hotspot.id)
            .order_by(Hotspot.brightness_k.desc(), Hotspot.confidence.desc(), Hotspot.id)
        )
        if source is not None:
            query = query.where(Hotspot.source == source)
        if bbox is not None:
            west, south, east, north = bbox
            query = query.where(Hotspot.lat.between(south, north))
            if west <= east:
                query = query.where(Hotspot.lon.between(west, east))
            else:
                # The box crosses the antimeridian.
                query = query.where(or_(Hotspot.lon >= west, Hotspot.lon <= east))
        rows = (await session.execute(query.limit(limit))).all()
        return [
            HotspotRead.model_validate(hotspot).model_copy(update={"observed_at_min": observed})
            for hotspot, observed in rows
        ]

    async def seed_if_empty(self, session: AsyncSession) -> int:
        """Store every synthetic incident if the table is empty; return the rows stored."""
        count = (await session.execute(select(func.count()).select_from(Hotspot))).scalar_one()
        if count:
            return 0
        incidents = synthetic.load_synthetic_hotspots(self._data_dir, self._now())
        stored = await self._upsert(session, incidents)
        logger.info("seeded synthetic hotspots", extra={"stored": stored})
        return stored

    async def _upsert(self, session: AsyncSession, hotspots: list[HotspotCreate]) -> int:
        """Insert hotspots, updating the ones already stored; return how many were written."""
        for start in range(0, len(hotspots), INSERT_CHUNK):
            rows = [h.model_dump() for h in hotspots[start : start + INSERT_CHUNK]]
            statement = insert(Hotspot).values(rows)
            statement = statement.on_conflict_do_update(
                index_elements=[Hotspot.source, Hotspot.lat, Hotspot.lon, Hotspot.detected_at],
                set_={
                    "brightness_k": statement.excluded.brightness_k,
                    "confidence": statement.excluded.confidence,
                    "retrieved_at": statement.excluded.retrieved_at,
                    "simulated": statement.excluded.simulated,
                },
            )
            await session.execute(statement)
        await session.commit()
        return len(hotspots)

    @staticmethod
    def _log(outcome: RefreshOutcome) -> RefreshOutcome:
        logger.info(
            "hotspot refresh",
            extra={
                "source": outcome.source.value,
                "stored": outcome.stored,
                "reason": outcome.reason,
            },
        )
        return outcome
