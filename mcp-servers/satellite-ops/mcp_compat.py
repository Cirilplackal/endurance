"""One import point for the MCP server classes, which moved between SDK versions.

The server runs on mcp 2.x (`MCPServer`). The backend's integration tests import this same
server code in the backend environment, which is on mcp 1.x (`FastMCP`) because
langchain-mcp-adapters needs mcp below 2. Both expose the same decorators used here.
"""

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef,import-not-found,attr-defined,unused-ignore]
    from mcp.server.fastmcp.exceptions import (  # type: ignore[no-redef,import-not-found,attr-defined,unused-ignore]
        ToolError,
    )

__all__ = ["MCPServer", "ToolError"]
