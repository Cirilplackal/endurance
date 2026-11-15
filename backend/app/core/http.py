"""Shared outbound HTTP client, created once at startup."""

import httpx
from fastapi import Request


def get_http_client(request: Request) -> httpx.AsyncClient:
    """FastAPI dependency: the shared HTTP client."""
    client: httpx.AsyncClient = request.app.state.http_client
    return client
