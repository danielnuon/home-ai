"""One HTTPS request through the egress proxy (spec v2 section 17.4; v1 10.5).

Security-critical. Used only by the lookup daemon. The proxy decides whether the host is allowed;
this module makes sure nothing goes around it, that no redirect is followed, and that an answer
can't be endless.

Queue task wl6 writes the body of `ProxyFetch.__call__`; the docstrings and constants are the
contract (pinned in ``test_factory_contracts.py``).
"""

import base64
import contextlib
import http.client
import json
import ssl
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aiplatform import ipc

PROFILE = "lookup"
TASK = "web-lookup"
TTL_SECONDS = 60
TIMEOUT_S = 10.0
DEADLINE_S = 20.0
MAX_BYTES = 2 * 1024 * 1024
USER_AGENT = "home-ai"


class FetchError(RuntimeError):
    """The request failed. ``status`` is the HTTP status, or 0 without one."""

    def __init__(self, reason: str, status: int = 0) -> None:
        """Carry a fixed reason; never a query, an address or the answer's text."""
        super().__init__(reason)
        self.status = status


def _read_response(resp: http.client.HTTPResponse, deadline: float) -> Any:
    """Read the response body in pieces and decode JSON.

    Raises FetchError for too-long, too-slow, unreadable, or unparseable responses.
    """
    total = 0
    pieces: list[bytes] = []
    while True:
        if time.monotonic() >= deadline:
            raise FetchError("the site took too long")
        chunk = resp.read1(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_BYTES:
            raise FetchError("the answer was too long")
        pieces.append(chunk)

    raw = b"".join(pieces)

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise FetchError("the answer could not be read") from None

    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        raise FetchError("the answer could not be read") from None


def _revoke_token(control: Path, token: str) -> None:
    """Revoke a token, ignoring any errors."""
    with contextlib.suppress(Exception):
        ipc.call(control, {"op": "revoke", "token": token})


def _issue_token(control: Path) -> str:
    """Issue a token and return it, or raise FetchError.

    Args:
        control: The control socket path.

    Returns:
        The token string.

    Raises:
        FetchError: If the proxy refuses or an OSError occurs.
    """
    try:
        token_resp = ipc.call(
            control,
            {
                "op": "issue",
                "profile": PROFILE,
                "task": TASK,
                "ttl_seconds": TTL_SECONDS,
            },
        )
    except (OSError, ValueError):
        raise FetchError("the site can't be reached") from None

    if not token_resp.get("ok"):
        raise FetchError("the web proxy refused")
    token = token_resp.get("token")
    if not isinstance(token, str) or not token:
        raise FetchError("the web proxy refused")
    return token


def _build_request(
    conn: http.client.HTTPSConnection,
    path: str,
    body: dict[str, Any] | None,
    headers: dict[str, str] | None,
) -> None:
    """Build and send an HTTP request.

    Args:
        conn: The HTTPS connection.
        path: The request path.
        body: Optional JSON body for POST.
        headers: Extra headers to include.
    """
    req_headers: dict[str, str] = {
        "Accept": "application/json",
        "Accept-Encoding": "identity",
        "User-Agent": USER_AGENT,
    }
    if body is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)

    body_bytes = json.dumps(body).encode() if body is not None else None

    if body is not None:
        conn.request("POST", path, body=body_bytes, headers=req_headers)
    else:
        conn.request("GET", path, headers=req_headers)


def _check_status(resp: http.client.HTTPResponse) -> None:
    """Check the HTTP response status.

    Args:
        resp: The HTTP response.

    Raises:
        FetchError: If the status is not 200.
    """
    if resp.status != 200:
        raise FetchError("the site answered with an error", resp.status)


@dataclass(frozen=True)
class ProxyFetch:
    """Sends requests through the proxy at ``proxy_host:proxy_port``."""

    control: Path = Path("/var/aiplatform/egress/control.sock")
    proxy_host: str = "127.0.0.1"
    proxy_port: int = 8405
    context: ssl.SSLContext = field(default_factory=ssl.create_default_context)
    """Checks certificates. Tests may pass one that trusts their own certificate."""

    def __call__(
        self, host: str, path: str, *, body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:  # fmt: skip
        """GET ``https://<host><path>``, or POST ``body`` as JSON, and decode the JSON answer.

        1. ``ipc.call(control, {"op": "issue", "profile": PROFILE, "task": TASK, "ttl_seconds":
           TTL_SECONDS})`` gives a token; no ``ok`` means ``FetchError("the web proxy refused")``.
        2. ``http.client.HTTPSConnection(proxy_host, proxy_port, timeout=TIMEOUT_S,
           context=context)`` with ``set_tunnel(host, 443, {"Proxy-Authorization": "Basic " +
           base64("<token>:x")})``. There is no path that connects without the proxy, and proxy
           settings in the environment are not read.
        3. Sent headers are ``Accept: application/json``, ``Accept-Encoding: identity``,
           ``User-Agent``, ``Content-Type: application/json`` with a body, and ``headers``.
           Nothing about the Owner, Brain or the Mac is added.
        4. Any status but 200 raises ``FetchError("the site answered with an error", status)``; a
           redirect is such a status and is never followed.
        5. The answer is read in pieces of at most 64 KiB. Past :data:`MAX_BYTES`, or past
           :data:`DEADLINE_S` since the start (``time.monotonic``), raises ``FetchError("the
           answer was too long")`` or ``FetchError("the site took too long")``.
        6. The connection is closed and the token revoked (``{"op": "revoke", "token": ...}``) on
           every path; a failed revoke is ignored, since the token lapses in a minute.

        ``OSError``, ``http.client.HTTPException`` and undecodable JSON become ``FetchError("the
        site can't be reached")`` or ``FetchError("the answer could not be read")``, raised
        ``from None``.

        Args:
            host: An exact host of the ``lookup`` profile.
            path: The path and query, starting with ``/``.
            body: The JSON to POST; None sends a GET.
            headers: Extra headers.

        Returns:
            The decoded JSON.

        Raises:
            FetchError: As above.
        """
        deadline = time.monotonic() + DEADLINE_S
        token = _issue_token(self.control)

        conn: http.client.HTTPSConnection | None = None
        try:
            conn = http.client.HTTPSConnection(
                self.proxy_host,
                self.proxy_port,
                timeout=TIMEOUT_S,
                context=self.context,
            )
            auth = base64.b64encode(f"{token}:x".encode()).decode()
            conn.set_tunnel(host, 443, {"Proxy-Authorization": "Basic " + auth})

            _build_request(conn, path, body, headers)

            if time.monotonic() >= deadline:
                raise FetchError("the site took too long")

            resp = conn.getresponse()
            if time.monotonic() >= deadline:
                raise FetchError("the site took too long")
            _check_status(resp)
            return _read_response(resp, deadline)

        except (OSError, http.client.HTTPException, ValueError):
            raise FetchError("the site can't be reached") from None
        except RecursionError:
            raise FetchError("the answer could not be read") from None

        finally:
            if conn is not None:
                with contextlib.suppress(Exception):
                    conn.close()
            _revoke_token(self.control, token)
