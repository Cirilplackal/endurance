"""Test doubles: a fake database engine, an offline Ollama transport and fake LLMs."""

from types import TracebackType

import httpx
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from pydantic import BaseModel

from app.llm.provider import LLMOutputError

VALID_MISSION_SPEC_JSON = (
    '{"objective": "Monitor the fire north of Los Angeles.",'
    ' "region_bbox": [-119.0, 34.0, -118.0, 35.0],'
    ' "required_capabilities": ["thermal", "optical"],'
    ' "priority": "high"}'
)


def fake_chat(*replies: str) -> FakeListChatModel:
    """Return a chat model that answers with `replies` in order, without a network."""
    return FakeListChatModel(responses=list(replies))


class FakeProvider:
    """Stands in for an LLMProvider; validates each canned reply against the schema."""

    name = "fake:model"

    def __init__(self, *replies: str) -> None:
        self._replies = list(replies)

    async def generate_structured[T: BaseModel](
        self, *, system: str, user: str, schema: type[T]
    ) -> T:
        """Return the next canned reply as `schema`, or raise `LLMOutputError`."""
        raw = self._replies.pop(0)
        try:
            return schema.model_validate_json(raw)
        except ValueError as exc:
            raise LLMOutputError("invalid output", raw) from exc


class FakeClock:
    """Deterministic clock: each call advances by `step_s` seconds."""

    def __init__(self, step_s: float) -> None:
        self._step_s = step_s
        self._now_s = 0.0

    def __call__(self) -> float:
        self._now_s += self._step_s
        return self._now_s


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
