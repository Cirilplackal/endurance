"""Shared hotspot service, created once at startup."""

from fastapi import Request

from app.services.hotspots import HotspotService


def get_hotspot_service(request: Request) -> HotspotService:
    """FastAPI dependency: the hotspot service created at startup."""
    service: HotspotService = request.app.state.hotspot_service
    return service
