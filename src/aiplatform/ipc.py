"""Unix-socket plumbing shared by the root daemons (spec 5.4, 10.9).

Each root daemon listens on a Unix socket under ``/var/aiplatform/run/`` and decides what a caller
may do from the caller's user ID, which the kernel reports for the connection and the caller
cannot forge. A request and its answer are each one JSON object on one line; a client may send
several requests on one connection.
"""

import json
import os
import socket
import socketserver
import stat
import struct
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

type Json = dict[str, Any]
type Handler = Callable[[int, Json], Json]

MAX_LINE = 64 * 1024
"""The longest request line accepted, in bytes; a longer one closes the connection."""
_BUSY = b'{"ok":false,"error":"busy"}\n'


# macOS: getsockopt(SOL_LOCAL, LOCAL_PEERCRED) returns struct xucred
# (cr_version, cr_uid, cr_ngroups, two bytes of padding, cr_groups[16]).
_SOL_LOCAL = 0
_LOCAL_PEERCRED = 0x001
_XUCRED = struct.Struct("=IIh2x16I")
# Linux: SO_PEERCRED returns struct ucred (pid, uid, gid). Used by CI, which runs on Linux.
_UCRED = struct.Struct("3i")


def peer_uid(sock: socket.socket) -> int:
    """The user ID of the process at the other end of a connected Unix socket."""
    if sys.platform == "darwin":
        raw = sock.getsockopt(_SOL_LOCAL, _LOCAL_PEERCRED, _XUCRED.size)
        _version, uid = struct.unpack_from("=II", raw)
        return int(uid)
    raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
    _pid, uid, _gid = _UCRED.unpack(raw)
    return int(uid)


def _answer(handler: Handler, uid: int, line: bytes) -> Json:
    try:
        request = json.loads(line)
    except ValueError:
        return {"ok": False, "error": "bad_request"}
    if not isinstance(request, dict):
        return {"ok": False, "error": "bad_request"}
    return handler(uid, request)


@dataclass(frozen=True)
class ConnectionLimits:
    """Limits for a daemon that callers could tie up (aivault design review R4)."""

    idle_timeout: float
    """Seconds a connection may wait between bytes before it is dropped."""
    max_connections: int
    """Connections served at once; one more is answered ``busy``."""


class _Connection(socketserver.StreamRequestHandler):
    server: "JsonLineServer"

    def handle(self) -> None:
        if not self.server.enter():
            self._send({"ok": False, "error": "busy"})
            return
        try:
            self.request.settimeout(self.server.idle_timeout)
            self._serve(peer_uid(self.request))
        except TimeoutError:
            return  # an idle or slow caller is dropped (aivault review R4)
        finally:
            self.server.leave()

    def _serve(self, uid: int) -> None:
        limit = self.server.max_line
        while line := self.rfile.readline(limit + 1):
            if len(line) > limit or not line.endswith(b"\n"):
                self._send({"ok": False, "error": "too_long"})
                return
            self._send(_answer(self.server.handler, uid, line))

    def _send(self, answer: Json) -> None:
        self.wfile.write(json.dumps(answer, separators=(",", ":")).encode() + b"\n")


class JsonLineServer(socketserver.ThreadingUnixStreamServer):
    """A threaded Unix-socket server that passes each request line, with its caller, to a handler.

    The socket file is world-connectable (mode 666 by default) on purpose: the handler, not the
    file mode, decides what each caller may do, from the peer user ID.
    """

    daemon_threads = True

    def __init__(
        self,
        path: Path,
        handler: Handler,
        *,
        mode: int = 0o666,
        max_line: int = MAX_LINE,
        limits: ConnectionLimits | None = None,
    ) -> None:
        """Bind the socket, replacing a stale one left by a previous run.

        Args:
            path: The socket file.
            handler: Answers each request with the caller's user ID.
            mode: The socket file's mode.
            max_line: The longest request line accepted, in bytes.
            limits: Idle timeout and connection cap; None keeps neither (the older daemons).
        """
        remove_stale_socket(path)
        self.handler = handler
        self.max_line = max_line
        self.idle_timeout = limits.idle_timeout if limits else None
        self.max_connections = limits.max_connections if limits else None
        self._open = 0
        self._count_lock = threading.Lock()
        super().__init__(str(path), _Connection)
        os.chmod(path, mode)

    def enter(self) -> bool:
        """Count a new connection; False when the cap is reached."""
        with self._count_lock:
            if self.max_connections is not None and self._open >= self.max_connections:
                return False
            self._open += 1
            return True

    def leave(self) -> None:
        """Count a connection as closed."""
        with self._count_lock:
            self._open -= 1

    def start_in_thread(self) -> threading.Thread:
        """Serve in a background thread (used by tests and by daemons with two sockets)."""
        thread = threading.Thread(target=self.serve_forever, daemon=True)
        thread.start()
        return thread


def remove_stale_socket(path: Path) -> None:
    """Remove a socket file left by a previous run; refuse to remove anything else."""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(mode):
        msg = f"{path} exists and is not a socket; refusing to replace it"
        raise FileExistsError(msg)
    path.unlink()


def _refused_busy(sock: socket.socket) -> bool:
    """Check if the socket already received the busy response.

    Never waits and never sends.  Returns True only when the exact busy
    message has been read from the socket.
    """
    reply = b""
    try:
        sock.setblocking(False)
        while not reply.endswith(b"\n") and len(reply) <= len(_BUSY):
            try:
                chunk = sock.recv(len(_BUSY) + 1 - len(reply))
            except OSError:
                break
            if not chunk:
                break
            reply += chunk
    except OSError:
        pass
    return reply == _BUSY


def call(path: Path, request: Json, *, timeout: float = 5.0) -> Json:
    """Send one request to a daemon's socket and return its answer.

    A service at its connection cap may answer `busy` and close before the
    request is sent; that answer is returned, and the request is never sent
    twice.

    Args:
        path: The daemon's socket.
        request: The request object.
        timeout: Seconds to wait for connecting and for each read.

    Returns:
        The daemon's answer object.

    Raises:
        ConnectionError: The daemon closed without answering, or answered with a non-object.
        BrokenPipeError: The connection was closed before the request was sent and the
            response was not the busy message.
        ConnectionResetError: Same as BrokenPipeError.
    """
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(str(path))
        try:
            sock.sendall(json.dumps(request, separators=(",", ":")).encode() + b"\n")
            # Never send again: the request may already have had an effect.
        except (BrokenPipeError, ConnectionResetError):
            if _refused_busy(sock):
                return {"ok": False, "error": "busy"}
            raise
        reply = b""
        while not reply.endswith(b"\n"):
            chunk = sock.recv(65536)
            if not chunk:
                msg = f"{path} closed the connection without an answer"
                raise ConnectionError(msg)
            reply += chunk
    answer = json.loads(reply)
    if not isinstance(answer, dict):
        msg = f"{path} answered with something other than an object"
        raise ConnectionError(msg)
    return answer
