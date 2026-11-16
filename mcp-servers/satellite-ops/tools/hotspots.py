"""Hotspot tool: wildfire detections in a region."""

from mcp.server.mcpserver import MCPServer

from backend_client import BackendClient, parse
from models import HotspotList, RegionBbox


def register(server: MCPServer, backend: BackendClient) -> None:
    """Add `get_hotspots` to `server`."""

    @server.tool(
        description=(
            "Get wildfire hotspots inside a region, strongest first, each with its source "
            "and confidence. Use this to find targets to observe."
        )
    )
    async def get_hotspots(region_bbox: RegionBbox) -> HotspotList:
        west, south, east, north = region_bbox
        data = await backend.get("/hotspots", {"bbox": f"{west},{south},{east},{north}"})
        return parse(HotspotList, data)
