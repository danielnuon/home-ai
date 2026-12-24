"""Search, open pages, search again: the steps of one lookup (spec v2 section 17.1).

Security-critical. The order of work is decided by this code. A page can influence two things
only: which of the results already found is opened, and whether another search is made. It never
gets a word into a search, and an address written inside a page is never opened.

Queue task wl16 writes the body of `Rounds.run`; the docstrings and constants are the contract
(pinned in ``test_factory_contracts.py``).
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, NoReturn

from aiplatform.web_lookup.reading import Point

type Ask = Callable[[list[dict[str, str]]], str]

MAX_SEARCHES = 3
MAX_OPENED = 3
"""For the whole lookup, and also the most links from the Owner's message that are opened."""
OPENED_PER_SEARCH = 2
MAX_ANSWERS = 3
MAX_POINTS = 12
MAX_SOURCES = 8
BUDGET_S = 75.0
"""No new search, page or model call starts after this long. What is known by then is the answer."""


class NothingToLookUp(ValueError):
    """The Owner's words hold nothing for the web."""


class DaemonRefused(RuntimeError):
    """The first request failed. ``code`` is the daemon's error code, or empty when unknown."""

    def __init__(self, code: str = "") -> None:
        """Carry the code only; never a query or an address."""
        super().__init__("the lookup did not happen")
        self.code = code


@dataclass(frozen=True)
class Found:
    """What a lookup brought back."""

    searched: tuple[str, ...]
    """What was really sent, in order: search words, ``weather in <place>``, or ``your link``."""
    urls: tuple[str, ...] = ()
    """The sources. A point's ``source`` counts from 1 in this list."""
    answers: tuple[str, ...] = ()
    points: tuple[Point, ...] = ()
    forecast: dict[str, Any] | None = None
    settled: bool = False
    unread: bool = False
    ignored: int = 0
    """How many results were left out because they held orders for an assistant."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


@dataclass(frozen=True)
class Rounds:
    """Runs one lookup."""

    write: Ask
    """The model call that writes what to look up."""
    reader: Ask
    """The model call, without tools, that reads results."""
    call: Callable[[dict[str, Any]], dict[str, Any]]
    """One request to the lookup daemon."""
    clock: Callable[[], float] = field(default=time.monotonic)

    def run(self, texts: Sequence[str], links: Sequence[str], today: date) -> Found:
        """Look up what the newest of ``texts`` asks.

        **Write.** ``query.parse(write(query.messages(texts, today, secrets.token_hex(8),
        tried)))``. A ``QueryError`` gets one more try with a new code. On the first search a
        second ``QueryError``, or None, is ``NothingToLookUp``.

        **Weather.** ``call({"op": "weather", "place", "days"})``. Gives ``forecast``,
        ``settled=True``, ``searched=("weather in <the forecast's place>",)`` and
        ``urls=(weather.SOURCE_URL,)``.

        **Page.** Opens the first :data:`MAX_OPENED` of ``links``, each with ``call({"op":
        "open", "url", "query": ""})`` and sifted alone with the last of ``texts`` as the question.
        ``searched=("your link",)``. No links is ``NothingToLookUp``. A page the daemon can't open
        is skipped; when none opens, ``DaemonRefused`` with the first code.

        **Search**, at most :data:`MAX_SEARCHES` times:

        1. ``call({"op": "search", "query", "when", "near_home"})``. The answer's ``sent`` goes in
           ``searched``. Pages whose address was seen in an earlier search are left out.
        2. ``sift.sift(reader, query, pages)``. Settled: stop.
        3. Up to :data:`OPENED_PER_SEARCH` of the pages in its ``open``, never one that is ignored
           or already opened, and :data:`MAX_OPENED` in all: ``call({"op": "open", "url", "query":
           <this query>})``, then `sift` with that one page. One that can't be opened is skipped.
           Settled: stop.
        4. Write again with ``tried`` = the queries written so far, and with nothing about what the
           pages said. None, a second ``QueryError``, a kind other than ``search`` or a query
           already tried (compared case-folded): stop.

        **Failures.** An answer whose ``ok`` is not True, or of the wrong shape, an ``OSError`` or
        a ``ValueError`` from ``call``: on the first request ``DaemonRefused(<code>)``, later stop
        and keep what is known. An error from ``write`` or ``reader`` passes through on the first
        search and stops a later one. Before every ``call``, ``write`` and `sift` after the first
        search, :data:`BUDGET_S` since the start is a stop too.

        **Together.** An ignored page counts once in ``ignored``, and nothing it gave is used, also
        when only its full text was caught. ``answers`` keeps the last :data:`MAX_ANSWERS`. Points
        from opened pages come first, then the others, at most :data:`MAX_POINTS`. ``urls`` is the
        addresses of those points in order of first use, at most :data:`MAX_SOURCES`; a point
        whose address would be past that is left out, and ``source`` is renumbered. Without points,
        ``urls`` is the first five addresses that were not ignored. ``unread`` when every sift that
        saw a page was unread.

        Args:
            texts: What the Owner typed on this branch, oldest first, the question last.
            links: Addresses in the Owner's messages that passed `search.safe_url`.
            today: The date on the Mac.

        Returns:
            What was found.

        Raises:
            NothingToLookUp: As above.
            DaemonRefused: As above.
        """  # noqa: DOC502 raised by the body the queue task writes
        _ = (texts, links, today)
        _not_written("wl16")
