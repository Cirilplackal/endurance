"""Shared pytest fixtures, and the event loop the async tests run on."""

import asyncio
import sys
from collections.abc import Callable, Mapping

import httpx
import pytest

from tests.factories import ollama_transport


def pytest_asyncio_loop_factories(
    config: pytest.Config, item: pytest.Item
) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
    """On Windows use the selector loop: psycopg, which the LangGraph checkpointer needs, refuses
    the default proactor loop. Elsewhere use the default loop."""
    if sys.platform == "win32":
        return {"selector": asyncio.SelectorEventLoop}
    return {"default": asyncio.new_event_loop}


@pytest.fixture
def make_ollama_client() -> Callable[[bool], httpx.AsyncClient]:
    """Factory for an HTTP client whose Ollama is running or stopped."""

    def _make(running: bool) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=ollama_transport(running))

    return _make
