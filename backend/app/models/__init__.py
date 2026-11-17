"""SQLAlchemy tables. Importing this package registers every table on `Base.metadata`."""

from app.models.base import Base
from app.models.hotspot import Hotspot
from app.models.mission import Mission
from app.models.observation import Observation
from app.models.satellite import Satellite

__all__ = ["Base", "Hotspot", "Mission", "Observation", "Satellite"]
