"""The egress proxy server (spec C9): CONNECT to port 443, or GET and HEAD to port 80.

A caller names its token as the user name in ``Proxy-Authorization: Basic``, which is what
``HTTPS_PROXY=http://<token>:x@<host>:8405`` makes standard clients send. The proxy checks the
token's profile against the destination host, resolves the name itself, refuses any non-public
answer, connects to the checked address, and records destination, bytes and profile when the
connection ends. It never reads or changes TLS traffic (the browser profile's TLS termination is
a later phase, 6.3).
"""

import base64
import contextlib
import socket
import socketserver
import threading
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from aiplatform.audit_logger.client import AuditSink
from aiplatform.egress_proxy import allowlist
from aiplatform.egress_proxy.grants import Grant, Grants
from aiplatform.policy import Policy

MAX_HEAD = 32 * 1024
IDLE_TIMEOUT = 300.0


class RefusedError(PermissionError):
    """The request is refused; the message is the reason and ``status`` the HTTP status."""

    def __init__(self, reason: str, status: int = 403) -> None:
        """Carry the reason and status."""
        super().__init__(reason)
        self.status = status


@dataclass(frozen=True)
class Target:
    """Where a request is going, and what to send first once connected."""

    method: str
    host: str
    port: int
    first_bytes: bytes


def _read_head(stream: socket.socket) -> bytes:
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = stream.recv(4096)
        if not chunk:
            raise RefusedError("connection closed before the request ended", 400)
        head += chunk
        if len(head) > MAX_HEAD:
            raise RefusedError("request head too large", 400)
    return head


def _headers(lines: list[str]) -> dict[str, str]:
    found = {}
    for raw in lines:
        name, _, value = raw.partition(":")
        if value:
            found[name.strip().lower()] = value.strip()
    return found


def token_of(headers: dict[str, str]) -> str:
    """The token from ``Proxy-Authorization: Basic``, or an empty string."""
    scheme, _, value = headers.get("proxy-authorization", "").partition(" ")
    if scheme.lower() != "basic":
        return ""
    try:
        decoded = base64.b64decode(value, validate=True).decode()
    except ValueError:
        return ""
    return decoded.partition(":")[0]


def parse_target(head: bytes) -> tuple[Target, dict[str, str]]:
    """The destination of a proxy request, and its headers.

    Args:
        head: The request head, up to and including the blank line, plus any bytes after it.

    Returns:
        The target and the request's headers.

    Raises:
        RefusedError: Not a CONNECT to 443 or a GET or HEAD to an ``http://`` URL on port 80.
    """
    text, _, rest = head.partition(b"\r\n\r\n")
    lines = text.decode("latin-1").split("\r\n")
    try:
        method, target, _version = lines[0].split(" ")
    except ValueError as exc:
        raise RefusedError("malformed request line", 400) from exc
    headers = _headers(lines[1:])
    if method == "CONNECT":
        host, _, port_text = target.rpartition(":")
        if not port_text.isdigit() or int(port_text) not in allowlist.CONNECT_PORTS:
            raise RefusedError("CONNECT is allowed only to port 443")
        return Target(method, allowlist.normalize_host(host), int(port_text), rest), headers
    if method not in allowlist.HTTP_METHODS:
        raise RefusedError(f"method {method} is refused; plain HTTP allows GET and HEAD")
    url = urlsplit(target)
    port = url.port or 80
    if url.scheme != "http" or port not in allowlist.HTTP_PORTS:
        raise RefusedError("plain HTTP requests must be absolute http:// URLs on port 80")
    path = (url.path or "/") + (f"?{url.query}" if url.query else "")
    keep = [ln for ln in lines[1:] if ln and not ln.lower().startswith(("proxy-", "connection"))]
    first = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{ln}\r\n" for ln in keep)
    first += "Connection: close\r\n\r\n"
    return Target(
        method, allowlist.normalize_host(url.hostname or ""), port, first.encode()
    ), headers


def _pump(src: socket.socket, dst: socket.socket, counter: list[int]) -> None:
    try:
        while chunk := src.recv(65536):
            dst.sendall(chunk)
            counter[0] += len(chunk)
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            dst.shutdown(socket.SHUT_WR)


class EgressProxy:
    """Decides and relays one connection at a time; safe to use from several threads."""

    def __init__(
        self,
        *,
        policy: Policy,
        grants: Grants,
        audit: AuditSink,
        resolver: allowlist.Resolver = allowlist.system_resolver,
        connector: Callable[[str, int], socket.socket] | None = None,
    ) -> None:
        """Use ``policy`` for profiles and ``grants`` for tokens."""
        self.policy = policy
        self.grants = grants
        self.audit = audit
        self.resolver = resolver
        self.connector = connector or (
            lambda address, port: socket.create_connection((address, port), timeout=10)
        )

    def authorize(self, target: Target, headers: dict[str, str]) -> tuple[Grant, list[str]]:
        """The caller's grant and the checked addresses for ``target``.

        Args:
            target: Where the request goes.
            headers: The request's headers (for the token).

        Returns:
            The grant and the public addresses to connect to.

        Raises:
            RefusedError: No valid token, a host outside the profile, or a non-public address.
        """
        grant = self.grants.lookup(token_of(headers))
        if grant is None:
            raise RefusedError("no valid proxy token", 407)
        reason = allowlist.host_allowed(self.policy, grant.profile, target.host)
        if reason:
            raise RefusedError(reason)
        try:
            addresses = allowlist.resolve_public(target.host, target.port, self.resolver)
        except PermissionError as exc:
            raise RefusedError(str(exc)) from exc
        return grant, addresses

    def serve(self, client: socket.socket) -> None:
        """Handle one client connection to the end."""
        client.settimeout(IDLE_TIMEOUT)
        grant: Grant | None = None
        target: Target | None = None
        try:
            target, headers = parse_target(_read_head(client))
            grant, addresses = self.authorize(target, headers)
            upstream = self.connector(addresses[0], target.port)
        except RefusedError as exc:
            self._refuse(client, target, grant, str(exc), exc.status)
            return
        except OSError as exc:
            self._refuse(client, target, grant, f"could not connect: {exc}", 502)
            return
        self._relay(client, upstream, target, grant)

    def _relay(
        self, client: socket.socket, upstream: socket.socket, target: Target, grant: Grant
    ) -> None:
        sent, received = [0], [0]
        with upstream:
            upstream.settimeout(IDLE_TIMEOUT)
            if target.method == "CONNECT":
                client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            if target.first_bytes:
                upstream.sendall(target.first_bytes)
                sent[0] += len(target.first_bytes)
            back = threading.Thread(target=_pump, args=(upstream, client, received), daemon=True)
            back.start()
            _pump(client, upstream, sent)
            back.join(IDLE_TIMEOUT)
        self.audit.emit(
            {
                "event": "egress.connection",
                "profile": grant.profile,
                "task": grant.task,
                "destination": f"{target.host}:{target.port}",
                "bytes_out": sent[0],
                "bytes_in": received[0],
            }
        )

    def _refuse(
        self,
        client: socket.socket,
        target: Target | None,
        grant: Grant | None,
        reason: str,
        status: int,
    ) -> None:
        self.audit.emit(
            {
                "event": "egress.refused",
                "profile": grant.profile if grant else None,
                "task": grant.task if grant else None,
                "destination": f"{target.host}:{target.port}" if target else None,
                "reason": reason,
            }
        )
        words = {400: "Bad Request", 403: "Forbidden", 407: "Proxy Authentication Required"}
        body = f"refused by the egress proxy: {reason}\n".encode()
        head = f"HTTP/1.1 {status} {words.get(status, 'Bad Gateway')}\r\n"
        if status == 407:
            head += 'Proxy-Authenticate: Basic realm="aiplatform"\r\n'
        head += f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        with contextlib.suppress(OSError):
            client.sendall(head.encode() + body)


class _Connection(socketserver.BaseRequestHandler):
    server: "EgressServer"

    def handle(self) -> None:
        self.server.proxy.serve(self.request)


class EgressServer(socketserver.ThreadingTCPServer):
    """The listening TCP socket, on 127.0.0.1:8405 by default (5.4)."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], proxy: EgressProxy) -> None:
        """Bind ``address`` for ``proxy``."""
        self.proxy = proxy
        super().__init__(address, _Connection)
