"""Seed the simulated fleet from data/satellite_profiles/fleet.json. Safe to run repeatedly.

Run after migrating: `uv run alembic upgrade head` then `uv run python -m scripts.seed`.
"""

import asyncio
import json
from pathlib import Path

from pydantic import TypeAdapter
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.db import create_engine
from app.models import Satellite
from app.schemas.satellite import SatelliteProfile

FLEET_FILE = Path("satellite_profiles") / "fleet.json"

_PROFILES = TypeAdapter(list[SatelliteProfile])


def load_profiles(data_dir: Path) -> list[SatelliteProfile]:
    """Read and validate the fleet profiles under `data_dir`."""
    raw = json.loads((data_dir / FLEET_FILE).read_text(encoding="utf-8"))
    return _PROFILES.validate_python(raw)


async def seed_satellites(session: AsyncSession, profiles: list[SatelliteProfile]) -> None:
    """Insert each satellite, or refresh its profile if it already exists."""
    if not profiles:
        return
    rows = [profile.model_dump(mode="json") for profile in profiles]
    statement = insert(Satellite).values(rows)
    # A re-run updates the static profile only: status, battery and storage are
    # operational state and must survive, and new rows take the column defaults.
    profile_columns = [name for name in SatelliteProfile.model_fields if name != "id"]
    statement = statement.on_conflict_do_update(
        index_elements=[Satellite.id],
        set_={name: statement.excluded[name] for name in profile_columns},
    )
    await session.execute(statement)
    await session.commit()


async def main() -> None:
    """Seed the database named by DATABASE_URL."""
    settings = get_settings()
    profiles = load_profiles(settings.data_dir)
    engine = create_engine(settings.database_url)
    try:
        async with async_sessionmaker(engine)() as session:
            await seed_satellites(session, profiles)
    finally:
        await engine.dispose()
    print(f"Seeded {len(profiles)} satellites.")


if __name__ == "__main__":
    asyncio.run(main())
