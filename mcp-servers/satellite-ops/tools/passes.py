"""Pass tool: when satellites fly over hotspots."""

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from backend_client import BackendClient, parse
from models import PassList, RegionBbox


def register(server: MCPServer, backend: BackendClient) -> None:
    """Add `find_passes` to `server`."""

    @server.tool(
        description=(
            "Find when each satellite will fly over hotspots in a region, as start and end "
            "sim minutes. Use this to choose observation times."
        )
    )
    async def find_passes(
        region_bbox: RegionBbox,
        window_min: Annotated[
            float | None,
            Field(gt=0, le=1440, description="Minutes to look ahead; default and maximum 1440."),
        ] = None,
    ) -> PassList:
        body: dict[str, object] = {"region_bbox": region_bbox}
        if window_min is not None:
            body["window_min"] = window_min
        return parse(PassList, await backend.post("/internal/passes", body))
