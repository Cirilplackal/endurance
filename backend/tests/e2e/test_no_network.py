"""The end-to-end tests run with the network blocked; this checks the block itself."""

import socket

import pytest


def test_a_connection_off_this_machine_is_refused() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(OSError, match="may not use the network"):
            sock.connect(("93.184.216.34", 443))


def test_a_connection_to_loopback_is_allowed_through() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        # Nothing listens on port 9, so the real connect refuses: the guard let it through.
        with pytest.raises(ConnectionRefusedError):
            sock.connect(("127.0.0.1", 9))
