"""Shared MCP client, created once at startup."""

from fastapi import Request

from app.mcp.client import McpClient


def get_mcp_client(request: Request) -> McpClient:
    """FastAPI dependency: the MCP client created at startup."""
    client: McpClient = request.app.state.mcp_client
    return client
