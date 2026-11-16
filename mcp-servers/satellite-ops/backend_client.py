"""HTTP client for the ENDURANCE backend: the only way this server reaches fleet data.

Every failure becomes a `BackendError`, an MCP tool error with a message a small model can act on.
This server has no database access and no simulation code.
"""

from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ValidationError

# Seconds to wait for the backend before reporting it as not answering.
TIMEOUT_S = 5.0


class BackendError(ToolError):
    """The backend could not give an answer; the message says what went wrong."""


def parse[T: BaseModel](model: type[T], data: Any) -> T:
    """Validate a backend response as `model`, or raise `BackendError`."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise BackendError(
            "The backend returned a response this tool does not understand."
        ) from exc


class BackendClient:
    """Calls the backend JSON API at `base_url`; `transport` lets tests avoid the network."""

    def __init__(
        self,
        base_url: str,
        timeout_s: float = TIMEOUT_S,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url, timeout=timeout_s, transport=transport
        )
        self._timeout_s = timeout_s

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET `path` and return the parsed JSON."""
        return await self._send("GET", path, params=params)

    async def post(self, path: str, body: dict[str, Any]) -> Any:
        """POST `body` as JSON to `path` and return the parsed JSON."""
        return await self._send("POST", path, json=body)

    async def _send(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise BackendError(
                f"The ENDURANCE backend did not answer within {self._timeout_s:g} seconds."
            ) from exc
        except httpx.HTTPError as exc:
            raise BackendError(
                f"The ENDURANCE backend is not reachable at {self._base_url}. "
                "Check that it is running."
            ) from exc
        if response.status_code >= 400:
            raise BackendError(_error_message(response))
        try:
            return response.json()
        except ValueError as exc:
            raise BackendError("The backend returned a response that is not JSON.") from exc


def _error_message(response: httpx.Response) -> str:
    """Return the backend's own error message, or a generic one with the status."""
    try:
        message = response.json()["error"]["message"]
    except ValueError, KeyError, TypeError:
        return f"The backend failed with status {response.status_code}."
    return str(message)
