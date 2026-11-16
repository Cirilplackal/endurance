"""The server is a thin adapter: it must not import the backend or open a database connection."""

import ast
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
SOURCE_FILES = [
    *SERVER_DIR.glob("*.py"),
    *(SERVER_DIR / "tools").glob("*.py"),
]
FORBIDDEN_ROOTS = {
    "app",
    "backend",
    "sqlalchemy",
    "asyncpg",
    "psycopg",
    "psycopg2",
    "alembic",
}


def _imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_source_files_were_found() -> None:
    names = {path.name for path in SOURCE_FILES}

    assert {"server.py", "backend_client.py", "models.py", "fleet.py", "passes.py"} <= names


def test_server_imports_nothing_from_the_backend_or_a_database_library() -> None:
    for path in SOURCE_FILES:
        assert not _imported_roots(path) & FORBIDDEN_ROOTS, path.name


def test_server_has_no_simulation_code() -> None:
    names = {path.name for path in SOURCE_FILES}

    assert not names & {"engine.py", "pass_finder.py", "clock.py", "observation_sim.py"}
