"""The lookup daemon's decisions: who may ask, what may leave, how often (spec v2 section 17.4).

Security-critical. The daemon runs as ``aiegress`` and answers one caller, Brain's account, on
``SOCKET``. It checks every query again itself, so a mistake in Brain can't send a number or an
address out. It logs that a lookup happened and never what it was.

The docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
"""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import unquote_plus

from aiplatform.audit_logger.client import AuditSink
from aiplatform.inference import scrubber
from aiplatform.web_lookup import query, search, weather
from aiplatform.web_lookup.transport import FetchError

SOCKET = Path("/var/aiplatform/web/lookup.sock")
CONFIG = Path("/etc/aiplatform/web-lookup.json")
"""``{"version": 1, "home_place": "<town>", "search": true, "town_in_searches": false}``, written at
the desk. The town the weather is for when the Owner names none; it never enters the repository.
It goes to the search company only with ``town_in_searches``, for questions like "a plumber near
me"."""
DAILY_SEARCHES = 100
DAILY_FORECASTS = 200
DAILY_PAGES = 150
MAX_KNOWN = 500
MESSAGES = {
    "forbidden": "Only Brain may look things up.",
    "bad_request": "That lookup is not well formed.",
    "private": "That search holds something private (a number, an address or an email), so it "
    "was not sent.",
    "limit": "Today's limit for web lookups is reached.",
    "off": "Web search is switched off on this Mac.",
    "no_place": "No town was named, and no home town is set.",
    "unknown_place": "No town by that name was found.",
    "unopened": "That page could not be opened.",
    "busy": "The search company refused for now (too many searches). Try again later.",
    "unreachable": "The web can't be reached right now.",
}
"""Every error's text. It never holds a query, an address or another program's words."""


class Fetch(Protocol):
    """`transport.ProxyFetch`, or a fake in tests."""

    def __call__(
        self, host: str, path: str, *, body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:  # fmt: skip
        """Return the decoded JSON answer of one request."""
        ...


_LIMITS = {"search": DAILY_SEARCHES, "open": DAILY_PAGES, "weather": DAILY_FORECASTS}
_KEYS = {
    "search": {"op", "query", "when", "near_home"},
    "open": {"op", "url", "query"},
    "weather": {"op", "place", "days"},
}
_BUSY = (429, 432, 433)
_MAX_UNQUOTED = 5
"""How many layers of percent-encoding are taken off a text before it is called private."""


class _Refused(Exception):
    """A request that ends here. ``sent`` is what had already left the Mac, None when nothing."""

    def __init__(self, code: str, sent: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.sent = sent


@contextmanager
def _sending(sent: str) -> Iterator[None]:
    """Give every failure of a request that left the Mac its code, and what was in it."""
    try:
        yield
    except _Refused as refused:
        raise _Refused(refused.code, sent) from None
    except FetchError as error:
        raise _Refused("busy" if error.status in _BUSY else "unreachable", sent) from None
    except (search.SearchError, weather.WeatherError):
        raise _Refused("unreachable", sent) from None


def _checked(form: dict[str, Any]) -> query.Lookup:
    """Put a request through the very check the model's answer passed in Brain.

    That check also tidies blank space. Brain sends words that are tidy already, so a line break
    or a tab here means the request did not come from it.
    """
    try:
        # Not escaped, so the length limit of the reply can't be reached by letters that JSON
        # would write as six characters.
        found = query.parse(json.dumps(form, ensure_ascii=False))
    except (query.QueryError, TypeError, ValueError, RecursionError):
        raise _Refused("bad_request") from None
    words: str = form["query"] if "query" in form else form["place"]
    if found is None or (found.query or found.place) != (words if words.strip() else ""):
        raise _Refused("bad_request")
    return found


def _private(text: str) -> bool:
    """Whether a text or an address holds something private, also written in percent codes."""
    for _ in range(_MAX_UNQUOTED):
        if not scrubber.scan(text).clear:
            return True
        plain = unquote_plus(text)
        if plain == text:
            return False
        text = plain
    return True


@dataclass
class LookupService:
    """Answers lookup requests. Safe to use from several threads."""

    fetch: Fetch
    audit: AuditSink
    callers: frozenset[int]
    today: Callable[[], date]
    home_place: str = ""
    search_on: bool = True
    town_in_searches: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _counted: tuple[date, dict[str, int]] | None = None
    """The day, and how many requests of each op were sent on it. Kept in memory only."""
    _known: dict[str, None] = field(default_factory=dict)
    """The last :data:`MAX_KNOWN` addresses a search returned. Kept in memory only."""

    def handle(self, uid: int, request: dict[str, Any]) -> dict[str, Any]:
        """Answer one request from the socket.

        ``{"op": "search", "query": <text>, "when": <text>, "near_home": <bool>}`` gives ``{"ok":
        True, "sent": <the words sent>, "pages": [{"url", "title", "text"}, ...]}`` from
        `search.parse_results`. With ``near_home``, ``town_in_searches`` and a ``home_place``, the
        words sent are ``"<query> near <home_place>"``; otherwise they are the query.
        ``{"op": "open", "url": <text>, "query": <text>}`` gives ``{"ok": True, "page": {"url",
        "title", "text"}}`` from `search.parse_open`; None is ``unopened``. ``{"op": "weather",
        "place": <text>, "days": <int>}`` gives ``{"ok": True, "forecast":
        <weather.parse_forecast>}``; a blank place means ``home_place``. Anything refused gives
        ``{"ok": False, "error": <code>, "message": MESSAGES[<code>]}``, and when the request had
        already been sent also ``"sent"``: the words or the place in it, empty for an ``open``. So
        the Owner sees what left the Mac when nothing came back, too.

        The checks run in this order, and nothing is sent before all have passed:

        1. ``uid`` not in ``callers``: ``forbidden``.
        2. Exactly the keys of the op; the query and place limits of `query.parse` (length,
           printable, no ``://`` or ``@``; the query of ``open`` may be empty), ``when`` one of
           ``query.WHEN``, ``near_home`` a bool, ``days`` 1 to 7, not a bool, and a ``url`` that
           `search.safe_url` accepts: ``bad_request``.
        3. A search or an open while ``search_on`` is False: ``off``. No place at all: ``no_place``.
        4. ``inference.scrubber.scan`` of the words to be sent or the place is not clear, as they
           are or with percent codes decoded: ``private``. The same for a
           ``url`` that no search returned lately (``_known``); one that a search returned holds
           nothing of the Owner's and is not scanned.
        5. The day's count for that op is at its limit: ``limit``. The count goes up before the
           request is sent, under the lock, and starts again when ``today()`` changes.

        ``FetchError`` with status 429, 432 or 433 is ``busy``; any other ``FetchError``,
        ``SearchError`` or ``WeatherError`` is ``unreachable``. A town the geocoder doesn't know is
        ``unknown_place``.

        One audit event for each request: ``{"event": "web.lookup", "op": "search" | "open" |
        "weather" | "other", "result": "ok" or the error code}``. It never holds the query, the
        place or the address.

        Args:
            uid: The caller, as the kernel reports it.
            request: The decoded request line.

        Returns:
            The answer.
        """
        op = request.get("op") if isinstance(request, dict) else None
        if not isinstance(op, str) or op not in _KEYS:
            op = "other"
        result = "unreachable"
        try:
            answer = self._answer(uid, op, request)
            result = "ok"
        except _Refused as refused:
            result = refused.code
            answer = {"ok": False, "error": result, "message": MESSAGES[result]}
            if refused.sent is not None:
                answer["sent"] = refused.sent
        finally:
            self.audit.emit({"event": "web.lookup", "op": op, "result": result})
        return answer

    def _answer(self, uid: int, op: str, request: dict[str, Any]) -> dict[str, Any]:
        """Check the caller and the keys, then let the op's own method check the rest and send."""
        if uid not in self.callers:
            raise _Refused("forbidden")
        if op == "other" or set(request) != _KEYS[op]:
            raise _Refused("bad_request")
        if op == "search":
            return self._search(request)
        if op == "open":
            return self._open(request)
        return self._weather(request)

    def _count(self, op: str) -> None:
        """Count one request of ``op`` before it is sent, or refuse it."""
        with self._lock:
            today = self.today()
            if self._counted is None or self._counted[0] != today:
                self._counted = (today, {})
            counts = self._counted[1]
            if counts.get(op, 0) >= _LIMITS[op]:
                raise _Refused("limit")
            counts[op] = counts.get(op, 0) + 1

    def _remember(self, urls: list[str]) -> None:
        """Keep the newest addresses; one seen again counts as new."""
        with self._lock:
            for url in urls:
                self._known.pop(url, None)
                self._known[url] = None
            while len(self._known) > MAX_KNOWN:
                del self._known[next(iter(self._known))]

    def _search(self, request: dict[str, Any]) -> dict[str, Any]:
        item = _checked({**_without_op(request), "kind": "search"})
        if not self.search_on:
            raise _Refused("off")
        sent = item.query
        if item.near_home and self.town_in_searches and self.home_place:
            sent = f"{sent} near {self.home_place}"
        if _private(sent):
            raise _Refused("private")
        self._count("search")
        body = search.request_body(sent, item.when)
        with _sending(sent):
            data = self.fetch(search.HOST, search.PATH, body=body, headers=search.HEADERS)
            pages = search.parse_results(data)
        self._remember([page.url for page in pages])
        found = [{"url": page.url, "title": page.title, "text": page.text} for page in pages]
        return {"ok": True, "sent": sent, "pages": found}

    def _open(self, request: dict[str, Any]) -> dict[str, Any]:
        url, words = search.safe_url(request["url"]), request["query"]
        if url is None:
            raise _Refused("bad_request")
        if words != "":
            form = {"kind": "search", "query": words, "when": "any", "near_home": False}
            words = _checked(form).query
        if not self.search_on:
            raise _Refused("off")
        with self._lock:
            known = url in self._known
        if _private(words) or (not known and _private(url)):
            raise _Refused("private")
        self._count("open")
        body = search.open_body(url, words)
        with _sending(""):
            data = self.fetch(search.HOST, search.OPEN_PATH, body=body, headers=search.HEADERS)
            page = search.parse_open(data, url)
            if page is None:
                raise _Refused("unopened")
        return {"ok": True, "page": {"url": page.url, "title": page.title, "text": page.text}}

    def _weather(self, request: dict[str, Any]) -> dict[str, Any]:
        item = _checked({**_without_op(request), "kind": "weather"})
        name = item.place or self.home_place
        if not name:
            raise _Refused("no_place")
        if _private(name):
            raise _Refused("private")
        self._count("weather")
        with _sending(name):
            found = self.fetch(weather.GEOCODING_HOST, weather.place_path(name))
            place = weather.parse_place(found)
            if place is None:
                raise _Refused("unknown_place")
            data = self.fetch(weather.FORECAST_HOST, weather.forecast_path(place, item.days))
            forecast = weather.parse_forecast(data, place, item.days)
        return {"ok": True, "forecast": forecast}


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """An object of the config file; ValueError when a key is there twice, as neither is sure."""
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError
    return dict(pairs)


def _without_op(request: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in request.items() if key != "op"}


def load_config(path: Path = CONFIG) -> tuple[str, bool, bool]:
    """``home_place``, ``search`` and ``town_in_searches`` from the config file.

    A missing file is ``("", True, False)``, and a missing ``town_in_searches`` is False. A file
    that is not an object with ``version`` 1, a ``home_place`` that is not text of at most 60
    characters or a ``search`` or ``town_in_searches`` that is not a bool gives ``("", False,
    False)``: a broken file switches search off rather than guessing.

    Args:
        path: The file.

    Returns:
        The home town (may be empty), whether search is on, and whether the town may go into one.
    """
    broken = ("", False, False)
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_once)
    except FileNotFoundError:
        return "", True, False
    except (OSError, ValueError, RecursionError):
        return broken
    # `type` and not ==: True equals 1 in Python.
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        return broken
    home, on, town = data.get("home_place"), data.get("search"), data.get("town_in_searches", False)
    if not isinstance(home, str) or len(home) > query.MAX_PLACE or not home.isprintable():
        return broken
    if not isinstance(on, bool) or not isinstance(town, bool):
        return broken
    return home.strip(), on, town
