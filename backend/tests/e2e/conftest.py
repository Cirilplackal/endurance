"""Fixtures for end-to-end tests: the integration app and database, with the network blocked.

The app, the database and the in-process MCP chain come from the integration fixtures, so the
end-to-end tests run the same stack and add only whole-mission scenarios on top.
"""

import ipaddress
import socket
from typing import Any

import pytest

from tests.integration.api.conftest import (  # noqa: F401 - fixtures used by name
    app,
    audit_log,
    client,
    firms_key,
    firms_transport,
    graph_nodes,
    mission_events,
    mission_runner,
    mission_tools,
    session_factory,
)
from tests.integration.conftest import database_url, fresh_database_url, session  # noqa: F401


def _is_local(address: Any) -> bool:
    """True for a Unix socket path or a loopback IP address, the only places a test may reach."""
    if isinstance(address, (str, bytes)):
        return True
    try:
        return ipaddress.ip_address(address[0]).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any connection that leaves this machine; Postgres on localhost still works."""
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guarded(real: Any) -> Any:
        def connect(sock: socket.socket, address: Any) -> Any:
            if not _is_local(address):
                raise OSError(f"end-to-end tests may not use the network (tried {address})")
            return real(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", guarded(real_connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guarded(real_connect_ex))
