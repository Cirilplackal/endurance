"""Observation tool: simulate one capture."""

from typing import Annotated

from pydantic import Field

from backend_client import BackendClient, parse
from mcp_compat import MCPServer
from models import Observation


def register(server: MCPServer, backend: BackendClient) -> None:
    """Add `simulate_observation` to `server`."""

    @server.tool(
        description=(
            "Simulate one satellite capturing one hotspot at a sim minute inside a pass. "
            "With the mission_id of an executing mission the capture is stored and the satellite "
            "charged once, and repeating it returns the stored one; without it the result is a "
            "preview. It fails if the hotspot is out of view or the satellite cannot capture."
        )
    )
    async def simulate_observation(
        satellite_id: Annotated[int, Field(ge=1, description="Satellite ID.")],
        hotspot_id: Annotated[int, Field(ge=1, description="Hotspot ID, from get_hotspots.")],
        at_min: Annotated[
            float, Field(allow_inf_nan=False, description="Sim minute, from find_passes.")
        ],
        mission_id: Annotated[
            int | None,
            Field(ge=1, description="Mission ID of an executing mission; omit for a preview."),
        ] = None,
    ) -> Observation:
        body: dict[str, object] = {
            "satellite_id": satellite_id,
            "hotspot_id": hotspot_id,
            "at_min": at_min,
        }
        if mission_id is not None:
            body["mission_id"] = mission_id
        return parse(Observation, await backend.post("/internal/observations", body))
