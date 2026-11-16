"""Fleet tools: list the satellites and read one satellite's status."""

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from backend_client import BackendClient, parse
from models import SatelliteList, SatelliteStatus


def register(server: MCPServer, backend: BackendClient) -> None:
    """Add `list_satellites` and `get_satellite_status` to `server`."""

    @server.tool(
        description=(
            "List all satellites with their sensor, status, battery and storage. "
            "Use this first to see what the fleet can do."
        )
    )
    async def list_satellites() -> SatelliteList:
        return parse(SatelliteList, await backend.get("/fleet"))

    @server.tool(
        description=(
            "Get one satellite's orbit, current position and resources by its ID. "
            "Use it to check a satellite before assigning it."
        )
    )
    async def get_satellite_status(
        satellite_id: Annotated[
            int, Field(ge=1, description="Satellite ID, from list_satellites.")
        ],
    ) -> SatelliteStatus:
        return parse(SatelliteStatus, await backend.get(f"/fleet/{satellite_id}"))
