"""The socket server's idle timeout and connection cap (aivault design review R4)."""

import json
import socket
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform.ipc import ConnectionLimits, JsonLineServer, call


@pytest.fixture
def server() -> Iterator[Path]:
    """A server that echoes the caller and allows one connection idle for 0.3 s."""
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        path = Path(folder) / "s.sock"
        srv = JsonLineServer(
            path,
            lambda uid, req: {"ok": True, "uid": uid},
            limits=ConnectionLimits(idle_timeout=0.3, max_connections=1),
        )
        srv.start_in_thread()
        try:
            yield path
        finally:
            srv.shutdown()
            srv.server_close()


def _connect(path: Path) -> socket.socket:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(2)
    sock.connect(str(path))
    return sock


def test_a_second_connection_is_busy_while_one_is_open(server: Path) -> None:
    """With the cap at one, a second caller is told busy; after the first leaves, calls work."""
    first = _connect(server)
    first.sendall(b'{"op": "x"}\n')
    assert json.loads(first.makefile().readline())["ok"] is True
    assert call(server, {"op": "y"}) == {"ok": False, "error": "busy"}
    first.close()
    time.sleep(0.1)
    assert call(server, {"op": "z"})["ok"] is True


def test_an_idle_connection_is_dropped(server: Path) -> None:
    """A caller that sends nothing is disconnected after the idle timeout, freeing the slot."""
    idle = _connect(server)
    time.sleep(0.6)
    assert idle.recv(1) == b""
    idle.close()
    assert call(server, {"op": "z"})["ok"] is True
