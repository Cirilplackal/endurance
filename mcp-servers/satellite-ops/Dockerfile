# satellite-ops MCP server image: Streamable HTTP on port 8100.
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Dependencies first, so source edits do not invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY server.py backend_client.py models.py mcp_compat.py ./
COPY tools ./tools

EXPOSE 8100
CMD ["uv", "run", "--no-dev", "--no-sync", "python", "server.py"]
