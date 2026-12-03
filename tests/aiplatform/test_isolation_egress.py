"""Phase 3: the egress proxy blocks unknown destinations (spec C9, 10.5, 24.1 exit criteria)."""

import base64
import socket
import threading
from collections.abc import Iterator

import pytest

from aiplatform.egress_proxy import allowlist
from aiplatform.egress_proxy.grants import Grants, control_handler
from aiplatform.egress_proxy.proxy import EgressProxy, EgressServer, RefusedError, parse_target
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.isolation_world import template_policy

POLICY = template_policy()
PUBLIC = "93.184.215.14"


@pytest.mark.parametrize(
    ("profile", "host", "allowed"),
    [
        ("registries", "pypi.org", True),
        ("registries", "PyPI.org.", True),
        ("registries", "evil-pypi.org", False),
        ("registries", "pypi.org.evil.com", False),
        ("models", "cdn-lfs.hf.co", True),
        ("models", "hf.co", False),
        ("research", "example.com", True),
        ("research", "www.linkedin.com", False),
        ("research", "10.0.0.1", False),
        ("docs", "example.com", False),
    ],
)
def test_host_allowlist(profile: str, host: str, allowed: bool) -> None:
    """Profiles allow exact hosts and listed wildcards; IP literals and exclusions are refused."""
    assert (allowlist.host_allowed(POLICY, profile, host) is None) is allowed


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "192.168.1.5",
        "100.100.1.1",
        "169.254.169.254",
        "::1",
        "::ffff:10.0.0.1",
    ],
)
def test_private_tailnet_and_loopback_answers_are_refused(address: str) -> None:
    """A name that resolves to the home network, the tailnet or the Mac is refused (rebinding)."""
    with pytest.raises(PermissionError):
        allowlist.resolve_public("pypi.org", 443, lambda _h, _p: [PUBLIC, address])


def test_parse_target_rules() -> None:
    """CONNECT only to 443; plain HTTP only GET and HEAD to port 80."""
    target, _ = parse_target(b"CONNECT pypi.org:443 HTTP/1.1\r\nHost: pypi.org\r\n\r\n")
    assert (target.host, target.port) == ("pypi.org", 443)
    for bad in (
        b"CONNECT pypi.org:22 HTTP/1.1\r\n\r\n",
        b"POST http://pypi.org/ HTTP/1.1\r\n\r\n",
        b"GET http://pypi.org:8080/ HTTP/1.1\r\n\r\n",
    ):
        with pytest.raises(RefusedError):
            parse_target(bad)


def test_control_socket_issues_tokens_only_to_the_tool_server() -> None:
    """Only the tool server's user may issue tokens, and never for the none profile."""
    handle = control_handler(Grants(), frozenset({501}), frozenset(POLICY.network_profiles))
    assert handle(502, {"op": "issue", "profile": "registries"}) == {
        "ok": False,
        "error": "forbidden",
    }
    assert not handle(501, {"op": "issue", "profile": "none"})["ok"]
    assert handle(501, {"op": "issue", "profile": "registries", "task": "T1"})["ok"]


def test_tokens_expire() -> None:
    """An expired token no longer grants anything."""
    now = [1000.0]
    grants = Grants(clock=lambda: now[0])
    token = grants.issue("registries", "T1", 60)
    assert grants.lookup(token) is not None
    now[0] += 61
    assert grants.lookup(token) is None


@pytest.fixture
def echo() -> Iterator[int]:
    """A TCP echo server standing in for a public host."""
    listener = socket.create_server(("127.0.0.1", 0))

    def serve() -> None:
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                while data := conn.recv(4096):
                    conn.sendall(data)

    threading.Thread(target=serve, daemon=True).start()
    yield listener.getsockname()[1]
    listener.close()


@pytest.fixture
def egress(echo: int, audit: RecordingAudit) -> Iterator[tuple[int, Grants]]:
    """A real proxy server whose public answers are routed to the echo server."""
    grants = Grants()
    proxy = EgressProxy(
        policy=POLICY,
        grants=grants,
        audit=audit,
        resolver=lambda host, _port: [PUBLIC] if host != "internal.test" else ["10.0.0.5"],
        connector=lambda _address, _port: socket.create_connection(("127.0.0.1", echo)),
    )
    server = EgressServer(("127.0.0.1", 0), proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], grants
    server.shutdown()


def _connect(port: int, host: str, token: str | None) -> tuple[socket.socket, bytes]:
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    auth = ""
    if token:
        auth = (
            "Proxy-Authorization: Basic "
            + base64.b64encode(f"{token}:x".encode()).decode()
            + "\r\n"
        )
    sock.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}\r\n{auth}\r\n".encode())
    return sock, sock.recv(4096)


def test_allowed_destination_is_relayed_and_logged(
    egress: tuple[int, Grants], audit: RecordingAudit
) -> None:
    """A registries token reaches pypi.org; destination, bytes and profile are recorded."""
    port, grants = egress
    sock, reply = _connect(port, "pypi.org", grants.issue("registries", "T1", 60))
    assert reply.startswith(b"HTTP/1.1 200")
    sock.sendall(b"ping")
    assert sock.recv(4) == b"ping"
    sock.close()
    for _ in range(50):
        if any(e["event"] == "egress.connection" for e in audit.events):
            break
        threading.Event().wait(0.05)
    record = next(e for e in audit.events if e["event"] == "egress.connection")
    assert record["destination"] == "pypi.org:443"
    assert record["profile"] == "registries"
    assert record["bytes_out"] >= 4


@pytest.mark.parametrize(
    ("host", "token_profile", "status"),
    [
        ("unknown.example", "registries", b"403"),
        ("internal.test", "research", b"403"),
        ("pypi.org", None, b"407"),
    ],
)
def test_unknown_destinations_are_blocked(
    egress: tuple[int, Grants],
    audit: RecordingAudit,
    host: str,
    token_profile: str | None,
    status: bytes,
) -> None:
    """Exit criterion: unknown destinations are blocked, and so is a call without a token (24.1)."""
    port, grants = egress
    token = grants.issue(token_profile, "T1", 60) if token_profile else None
    sock, reply = _connect(port, host, token)
    sock.close()
    assert reply.split(b" ")[1] == status
    assert any(e["event"] == "egress.refused" for e in audit.events)
