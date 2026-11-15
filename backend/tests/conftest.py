"""Shared pytest fixtures."""

from collections.abc import Callable

import httpx
import pytest

from tests.factories import ollama_transport


@pytest.fixture
def make_ollama_client() -> Callable[[bool], httpx.AsyncClient]:
    """Factory for an HTTP client whose Ollama is running or stopped."""

    def _make(running: bool) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=ollama_transport(running))

    return _make
