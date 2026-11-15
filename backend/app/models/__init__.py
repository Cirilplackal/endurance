"""SQLAlchemy tables. Importing this package registers every table on `Base.metadata`."""

from app.models.base import Base
from app.models.satellite import Satellite

__all__ = ["Base", "Satellite"]
