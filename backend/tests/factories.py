"""Test doubles: a fake database engine and an offline Ollama transport."""

from types import TracebackType

import httpx


class FakeConnection:
    """Stands in for an AsyncConnection; accepts any statement."""

    async def execute(self, _statement: object) -> None:
        """Pretend the statement ran."""

    async def __aenter__(self) -> FakeConnection:
        return self

    async def __aexit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        return None


class FakeEngine:
    """Stands in for an AsyncEngine; `reachable=False` simulates Postgres being down."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable

    def connect(self) -> FakeConnection:
        """Return a connection, or fail the way a refused socket does."""
        if not self.reachable:
            raise ConnectionRefusedError("postgres is not reachable")
        return FakeConnection()


def ollama_transport(running: bool) -> httpx.MockTransport:
    """Return a transport that answers like Ollama, or refuses the connection."""

    def handler(request: httpx.Request) -> httpx.Response:
        if not running:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json={"models": []})

    return httpx.MockTransport(handler)
