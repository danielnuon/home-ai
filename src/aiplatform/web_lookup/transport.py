"""One HTTPS request through the egress proxy (spec v2 section 17.4; v1 10.5).

Security-critical. Used only by the lookup daemon. The proxy decides whether the host is allowed;
this module makes sure nothing goes around it, that no redirect is followed, and that an answer
can't be endless.

Queue task wl6 writes the body of `ProxyFetch.__call__`; the docstrings and constants are the
contract (pinned in ``test_factory_contracts.py``).
"""

import ssl
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
        """  # noqa: DOC502 raised by the body the queue task writes
        _ = (host, path, body, headers)
        _not_written("wl6")
