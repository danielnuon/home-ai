"""The lookup daemon's decisions: who may ask, what may leave, how often (spec v2 section 17.4).

Security-critical. The daemon runs as ``aiegress`` and answers one caller, Brain's account, on
``SOCKET``. It checks every query again itself, so a mistake in Brain can't send a number or an
address out. It logs that a lookup happened and never what it was.

Queue task wl7 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, NoReturn, Protocol

from aiplatform.audit_logger.client import AuditSink

SOCKET = Path("/var/aiplatform/web/lookup.sock")
CONFIG = Path("/etc/aiplatform/web-lookup.json")
"""``{"version": 1, "home_place": "<town>", "search": true}``, written at the desk. The town the
weather is for when the Owner names none; it never enters the repository."""
DAILY_SEARCHES = 100
DAILY_FORECASTS = 200
MESSAGES = {
    "forbidden": "Only Brain may look things up.",
    "bad_request": "That lookup is not well formed.",
    "private": "That search holds something private (a number, an address or an email), so it "
    "was not sent.",
    "limit": "Today's limit for web lookups is reached.",
    "off": "Web search is switched off on this Mac.",
    "no_place": "No town was named, and no home town is set.",
    "unknown_place": "No town by that name was found.",
    "busy": "The search company refused for now (too many searches). Try again later.",
    "unreachable": "The web can't be reached right now.",
}
"""Every error's text. An answer never holds a query, an address or another program's words."""


class Fetch(Protocol):
    """`transport.ProxyFetch`, or a fake in tests."""

    def __call__(
        self, host: str, path: str, *, body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:  # fmt: skip
        """Return the decoded JSON answer of one request."""
        ...


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


@dataclass
class LookupService:
    """Answers lookup requests. Safe to use from several threads."""

    fetch: Fetch
    audit: AuditSink
    callers: frozenset[int]
    today: Callable[[], date]
    home_place: str = ""
    search_on: bool = True
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _counted: tuple[date, int, int] | None = None
    """The day, and the searches and forecasts sent on it. Kept in memory only."""

    def handle(self, uid: int, request: dict[str, Any]) -> dict[str, Any]:
        """Answer one request from the socket.

        ``{"op": "search", "query": <text>}`` gives ``{"ok": True, "pages": [{"url", "title",
        "text"}, ...]}`` from `search.parse_results`. ``{"op": "weather", "place": <text>, "days":
        <int>}`` gives ``{"ok": True, "forecast": <weather.parse_forecast>}``; a blank place means
        ``home_place``. Anything refused gives ``{"ok": False, "error": <code>, "message":
        MESSAGES[<code>]}``.

        The checks run in this order, and nothing is sent before all have passed:

        1. ``uid`` not in ``callers``: ``forbidden``.
        2. Exactly the keys of the op; the query and place limits of `query.parse` (length,
           printable, no ``://`` or ``@``) and ``days`` 1 to 7, not a bool: ``bad_request``.
        3. A search while ``search_on`` is False: ``off``. No place at all: ``no_place``.
        4. ``inference.scrubber.scan`` of the query or the place is not clear: ``private``.
        5. The day's count for that kind is at its limit: ``limit``. The count goes up before the
           request is sent, under the lock, and starts again when ``today()`` changes.

        ``FetchError`` with status 429, 432 or 433 is ``busy``; any other ``FetchError``,
        ``SearchError`` or ``WeatherError`` is ``unreachable``. A town the geocoder doesn't know is
        ``unknown_place``.

        One audit event for each request: ``{"event": "web.lookup", "op": "search" | "weather" |
        "other", "result": "ok" or the error code}``. It never holds the query or the place.

        Args:
            uid: The caller, as the kernel reports it.
            request: The decoded request line.

        Returns:
            The answer.
        """
        _ = (uid, request)
        _not_written("wl7")


def load_config(path: Path = CONFIG) -> tuple[str, bool]:
    """``home_place`` and ``search`` from the config file.

    A missing file is ``("", True)``. A file that is not an object with ``version`` 1, a
    ``home_place`` that is not text of at most 60 characters or a ``search`` that is not a bool
    gives ``("", False)``: a broken file switches search off rather than guessing.

    Args:
        path: The file.

    Returns:
        The home town (may be empty) and whether search is on.
    """
    _ = path
    _not_written("wl7")
