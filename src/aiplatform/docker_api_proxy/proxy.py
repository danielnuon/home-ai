"""The Docker API proxy server: one HTTP request per connection, checked, then forwarded.

It listens on ``/var/aiplatform/docker/docker.sock`` (owner:aidocker, 660; spec 5.4) and forwards
to Colima's Docker socket. Only callers whose user ID is allowed may use it, whatever the file
mode says. Requests are parsed here rather than streamed through, so a body is read whole (up to
``MAX_BODY``) and checked before any byte reaches Docker; chunked request bodies and connection
upgrades (attach, exec streams) are refused. Every refusal and every creation is audited.
"""

import json
import socket
import socketserver
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from aiplatform import ipc
from aiplatform.audit_logger.client import AuditSink
from aiplatform.docker_api_proxy import rules
from aiplatform.isolation.colima import EGRESS_SUBNET
from aiplatform.isolation.paths import DataRoot
from aiplatform.policy import Policy

MAX_HEAD = 64 * 1024
MAX_BODY = 1024 * 1024


class BadRequestError(ValueError):
    """The request is not HTTP/1.1 the proxy can check."""


@dataclass(frozen=True)
class Request:
    """A parsed HTTP request."""

    method: str
    target: str
    headers: dict[str, str]
    body: bytes

    @property
    def path(self) -> str:
        """The path without the query."""
        return urlsplit(self.target).path

    @property
    def query(self) -> dict[str, list[str]]:
        """The query parameters."""
        return parse_qs(urlsplit(self.target).query)


def _read_head(stream: Any) -> str:
    head = b""
    while not head.endswith(b"\r\n\r\n"):
        line = stream.readline(MAX_HEAD)
        if not line:
            raise BadRequestError("connection closed before the request ended")
        head += line
        if len(head) > MAX_HEAD:
            raise BadRequestError("request head too large")
    return head.decode("latin-1")


def _parse_head(head: str) -> tuple[str, str, dict[str, str]]:
    lines = head.split("\r\n")
    try:
        method, target, version = lines[0].split(" ")
    except ValueError as exc:
        raise BadRequestError("malformed request line") from exc
    if version not in ("HTTP/1.0", "HTTP/1.1"):
        raise BadRequestError("unsupported HTTP version")
    if any(ch in line for line in lines for ch in "\r\n\x00"):
        # A bare CR or LF would end a header line for Docker but not here, letting a caller
        # slip a header (Transfer-Encoding, a second request) past the checks.
        raise BadRequestError("bare CR, LF or NUL in the request head")
    headers = {}
    for raw in lines[1:]:
        if raw:
            name, _, value = raw.partition(":")
            if not name or name != name.strip() or " " in name or "\t" in name:
                raise BadRequestError("malformed header name")
            headers[name.lower()] = value.strip()
    return method, target, headers


def read_request(stream: Any) -> Request:
    """Read one request from a binary stream.

    Args:
        stream: A buffered binary reader (a socket's ``makefile('rb')``).

    Returns:
        The request.

    Raises:
        BadRequestError: Malformed, too large, chunked or an upgrade.
    """
    method, target, headers = _parse_head(_read_head(stream))
    if "transfer-encoding" in headers:
        raise BadRequestError("chunked request bodies are refused")
    if "upgrade" in headers or "upgrade" in headers.get("connection", "").lower():
        raise BadRequestError("connection upgrades (attach, exec) are refused")
    length = int(headers.get("content-length", "0") or "0")
    if not 0 <= length <= MAX_BODY:
        raise BadRequestError("request body too large")
    body = stream.read(length) if length else b""
    if len(body) != length:
        raise BadRequestError("request body shorter than its Content-Length")
    return Request(method, target, headers, body)


def _json_body(request: Request) -> dict[str, Any]:
    try:
        body = json.loads(request.body or b"{}")
    except ValueError as exc:
        raise BadRequestError("body is not JSON") from exc
    if not isinstance(body, dict):
        raise BadRequestError("body is not a JSON object")
    return body


def http_response(status: int, message: str) -> bytes:
    """A small JSON error response in Docker's shape (``{"message": ...}``)."""
    body = json.dumps({"message": message}).encode()
    reason = {400: "Bad Request", 403: "Forbidden", 502: "Bad Gateway"}.get(status, "Error")
    head = (
        f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
    )
    return head.encode() + body


def _forward_bytes(request: Request) -> bytes:
    keep = {k: v for k, v in request.headers.items() if k not in ("connection", "host")}
    keep["host"] = "docker"
    keep["connection"] = "close"
    keep["content-length"] = str(len(request.body))
    head = f"{request.method} {request.target} HTTP/1.1\r\n"
    head += "".join(f"{k}: {v}\r\n" for k, v in keep.items()) + "\r\n"
    return head.encode("latin-1") + request.body


class DockerApiProxy:
    """The decisions and the forwarding, independent of the listening socket."""

    def __init__(
        self,
        *,
        upstream: Path,
        policy: Policy,
        data_root: DataRoot,
        allowed_uids: frozenset[int],
        audit: AuditSink,
    ) -> None:
        """Forward to ``upstream`` for callers in ``allowed_uids``."""
        self.upstream = upstream
        self.policy = policy
        self.data_root = data_root
        self.allowed_uids = allowed_uids
        self.audit = audit

    def decide(self, uid: int, request: Request) -> str | None:
        """The reason to refuse ``request`` from ``uid``, or None to forward it."""
        if uid not in self.allowed_uids:
            return f"user {uid} may not use the Docker API proxy"
        if not rules.plain_target(request.target):
            return "the request target must be a plain path (no dot segments, escapes or host)"
        found = rules.match(request.method, request.path)
        if found is None:
            return f"{request.method} {request.path} is not an allowed Docker API call"
        problems: list[str] = []
        if found.kind is rules.Kind.CREATE:
            problems = rules.check_create(_json_body(request), self.policy, self.data_root)
        elif found.kind is rules.Kind.PULL:
            problems = rules.check_pull(request.query)
        elif found.kind is rules.Kind.NETWORK:
            problems = rules.check_network(_json_body(request), EGRESS_SUBNET)
        elif found.kind is rules.Kind.MANAGED:
            problems = self._check_managed(found.container_id or "", request)
        return "; ".join(problems) or None

    def _check_managed(self, container_id: str, request: Request) -> list[str]:
        if request.path.endswith("/start") and request.body.strip() not in (b"", b"{}", b"null"):
            return ["start takes no body (host settings belong in create)"]
        labels = self.container_labels(container_id)
        if labels.get(rules.MANAGED_LABEL) != "1":
            return [f"container {container_id} was not created through the proxy"]
        return []

    def container_labels(self, container_id: str) -> dict[str, str]:
        """The labels of a container, read from Docker; empty when it does not exist."""
        get = Request("GET", f"/containers/{container_id}/json", {}, b"")
        status, body = self._exchange(get)
        if status != 200:
            return {}
        try:
            labels = json.loads(body).get("Config", {}).get("Labels") or {}
        except (ValueError, AttributeError):
            return {}
        return {str(k): str(v) for k, v in labels.items()}

    def _exchange(self, request: Request) -> tuple[int, bytes]:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as up:
            up.settimeout(10)
            up.connect(str(self.upstream))
            up.sendall(_forward_bytes(request))
            data = b""
            while chunk := up.recv(65536):
                data += chunk
        head, _, body = data.partition(b"\r\n\r\n")
        status = int(head.split(b" ", 2)[1]) if head else 502
        if b"transfer-encoding: chunked" in head.lower():
            body = _dechunk(body)
        return status, body

    def serve(self, uid: int, client: socket.socket) -> None:
        """Handle one connection: read, decide, then forward or refuse."""
        stream = client.makefile("rb")
        try:
            request = read_request(stream)
            reason = self.decide(uid, request)
        except BadRequestError as exc:
            self._refuse(client, uid, None, str(exc), 400)
            return
        if reason is not None:
            self._refuse(client, uid, request, reason, 403)
            return
        if rules.match(request.method, request.path) == rules.Match(rules.Kind.CREATE):
            self.audit.emit({"event": "docker_proxy.create", "uid": uid, "args": _summary(request)})
        self._relay(client, request)

    def _refuse(
        self, client: socket.socket, uid: int, request: Request | None, reason: str, status: int
    ) -> None:
        where = f"{request.method} {request.path}" if request else "unparsed request"
        self.audit.emit(
            {"event": "docker_proxy.refused", "uid": uid, "request": where, "reason": reason}
        )
        client.sendall(http_response(status, f"refused by the Docker API proxy: {reason}"))

    def _relay(self, client: socket.socket, request: Request) -> None:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as up:
                up.connect(str(self.upstream))
                up.sendall(_forward_bytes(request))
                while chunk := up.recv(65536):
                    client.sendall(chunk)
        except OSError as exc:
            client.sendall(http_response(502, f"Docker is unavailable: {exc}"))


def _dechunk(body: bytes) -> bytes:
    out = b""
    while body:
        size_line, _, rest = body.partition(b"\r\n")
        size = int(size_line.split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out += rest[:size]
        body = rest[size + 2 :]
    return out


def _summary(request: Request) -> dict[str, Any]:
    body = json.loads(request.body or b"{}")
    labels = body.get("Labels") or {}
    return {
        "image": body.get("Image"),
        "class": labels.get(rules.CLASS_LABEL),
        "lane": labels.get(rules.LANE_LABEL),
        "network": (body.get("HostConfig") or {}).get("NetworkMode"),
    }


class _Connection(socketserver.BaseRequestHandler):
    server: "ProxyServer"

    def handle(self) -> None:
        self.server.proxy.serve(ipc.peer_uid(self.request), self.request)


class ProxyServer(socketserver.ThreadingUnixStreamServer):
    """The listening socket (mode 660 by default; the group decides who can connect)."""

    daemon_threads = True

    def __init__(self, path: Path, proxy: DockerApiProxy, *, mode: int = 0o660) -> None:
        """Bind ``path`` for ``proxy``."""
        ipc.remove_stale_socket(path)
        self.proxy = proxy
        super().__init__(str(path), _Connection)
        path.chmod(mode)
