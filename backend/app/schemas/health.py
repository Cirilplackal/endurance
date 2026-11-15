"""Response schema for GET /health."""

from typing import Literal

from pydantic import BaseModel

DependencyStatus = Literal["ok", "down"]


class HealthResponse(BaseModel):
    """Status of the services the backend depends on."""

    db: DependencyStatus
    ollama: DependencyStatus
