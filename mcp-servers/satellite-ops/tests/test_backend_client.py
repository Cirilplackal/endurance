"""Unit tests for the backend client: URLs, timeout and error messages."""

import httpx
import pytest

from backend_client import TIMEOUT_S, BackendClient, BackendError


def _client(
    handler: httpx.MockTransport | object, base_url: str = "http://backend.test/"
) -> BackendClient:
    return BackendClient(base_url, transport=handler)  # type: ignore[arg-type]


def test_timeout_is_five_seconds() -> None:
    assert TIMEOUT_S == 5.0


async def test_get_sends_query_parameters_and_returns_json() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    result = await _client(httpx.MockTransport(handler)).get("/hotspots", {"bbox": "1,2,3,4"})

    assert result == {"ok": True}
    assert str(seen[0].url) == "http://backend.test/hotspots?bbox=1%2C2%2C3%2C4"


async def test_post_sends_the_body_as_json() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    await _client(httpx.MockTransport(handler)).post("/internal/passes", {"window_min": 60})

    assert seen[0].method == "POST"
    assert seen[0].headers["content-type"] == "application/json"
    assert b"window_min" in seen[0].content


async def test_client_uses_the_configured_timeout() -> None:
    client = BackendClient(
        "http://backend.test",
        timeout_s=2.0,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})),
    )

    assert client._client.timeout.read == 2.0  # noqa: SLF001


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (404, {"error": {"code": "not_found", "message": "No such thing."}}, "No such thing."),
        (409, {"error": {"code": "conflict", "message": "Cannot do that."}}, "Cannot do that."),
        (500, {"detail": "boom"}, "status 500"),
    ],
)
async def test_error_statuses_become_backend_errors(
    status: int, body: dict[str, object], expected: str
) -> None:
    client = _client(httpx.MockTransport(lambda _r: httpx.Response(status, json=body)))

    with pytest.raises(BackendError, match=expected):
        await client.get("/anything")


async def test_connection_failure_names_the_backend_address() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(BackendError, match="not reachable at http://backend.test"):
        await _client(httpx.MockTransport(refuse)).get("/fleet")
