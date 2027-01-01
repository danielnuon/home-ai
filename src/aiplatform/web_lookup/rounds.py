"""Search, open pages, search again: the steps of one lookup (spec v2 section 17.1).

Security-critical. The order of work is decided by this code. A page can influence two things
only: which of the results already found is opened, and whether another search is made. It never
gets a word into a search, and an address written inside a page is never opened.

The docstrings and constants are the contract
(pinned in ``test_factory_contracts.py``).
"""

import secrets
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from aiplatform.web_lookup import query, reading, search, service, sift, weather
from aiplatform.web_lookup.reading import Page, Point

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
    """The first request failed. ``code`` is the daemon's error code, or empty when unknown.

    ``sent`` is what may have left the Mac all the same, written as in ``Found.searched``.
    """

    def __init__(self, code: str = "", sent: tuple[str, ...] = ()) -> None:
        """Keep both; the message itself never holds a query or an address."""
        super().__init__("the lookup did not happen")
        self.code = code
        self.sent = sent


@dataclass(frozen=True)
class Found:
    """What a lookup brought back."""

    searched: tuple[str, ...]
    """What was sent, in order: search words, ``weather in <place>``, or ``your link``. Also a
    request that failed, unless it surely never left the Mac."""
    urls: tuple[str, ...] = ()
    """The sources. A point's ``source`` counts from 1 in this list."""
    answers: tuple[str, ...] = ()
    points: tuple[Point, ...] = ()
    forecast: dict[str, Any] | None = None
    settled: bool = False
    unread: bool = False
    ignored: int = 0
    """How many results were left out because they held orders for an assistant."""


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

    def run(
        self,
        texts: Sequence[str],
        links: Sequence[str],
        today: date,
        stopped: Callable[[], bool] = lambda: False,
    ) -> Found:
        """Look up what the newest of ``texts`` asks.

        **Write.** ``query.parse_written(write(query.messages(texts, today, secrets.token_hex(8),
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
        and keep what is known. An error from ``write`` passes through on the first search and stops
        a later one. An error from ``reader`` is a stop, and what it was reading counts as unread.
        Before every ``call``, ``write`` and ``reader`` call, ``stopped()`` or :data:`BUDGET_S`
        since the start is a stop too, so nothing more is sent once the Owner has stopped it.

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
            stopped: Whether the Owner has stopped the reply.

        Returns:
            What was found.

        Raises:
            NothingToLookUp: As above.
            DaemonRefused: As above.
        """
        run = _Run(self, tuple(texts), today, self.clock(), stopped)
        try:
            first = run.write()
            if first is None:
                raise NothingToLookUp
            if first.kind == "weather":
                return run.weather(first)
            if first.kind == "page":
                if not links:
                    raise NothingToLookUp
                run.links(links)
            else:
                run.searches(first)
        except DaemonRefused as refused:
            if not run.sent:
                raise DaemonRefused(refused.code, tuple(run.failed)) from None
        except _Stop:
            pass
        return run.result()


class _Stop(Exception):
    """A deadline or a failed follow-up ends a lookup without losing earlier work."""


def _page(raw: object) -> Page:
    """Accept only a daemon page with a usable address and both text fields."""
    if not isinstance(raw, dict):
        raise DaemonRefused
    url = search.safe_url(raw.get("url"))
    title, text = raw.get("title"), raw.get("text")
    if url is None or not isinstance(title, str) or not isinstance(text, str) or not text.strip():
        raise DaemonRefused
    return Page(url, title, text)


@dataclass(frozen=True)
class _Read:
    """Keep the reader's local source numbers tied to exactly the pages it saw."""

    urls: tuple[str, ...]
    reply: sift.Sifted
    opened: bool

    def usable(self) -> tuple[str, ...]:
        """Exclude pages screened out before this answer was accepted."""
        return tuple(url for i, url in enumerate(self.urls, 1) if i not in self.reply.ignored)


def _citations(reads: list[_Read], ignored: set[str]) -> tuple[tuple[str, ...], tuple[Point, ...]]:
    """Assign numbers by first use, preferring facts from opened pages over snippets."""
    numbers: dict[str, int] = {}
    points: list[Point] = []
    for batch in sorted(reads, key=lambda item: not item.opened):
        for point in batch.reply.points:
            url = batch.urls[point.source - 1]
            if url in ignored or (url not in numbers and len(numbers) >= MAX_SOURCES):
                continue
            points.append(Point(point.text, numbers.setdefault(url, len(numbers) + 1)))
            if len(points) == MAX_POINTS:
                return tuple(numbers), tuple(points)
    if not numbers:
        pages = (url for batch in reads for url in batch.urls if url not in ignored)
        return tuple(dict.fromkeys(pages))[:5], ()
    return tuple(numbers), tuple(points)


@dataclass
class _Run:
    """Keep the writer's Owner-only history separate from the tool-less reader's findings."""

    model: Rounds
    texts: tuple[str, ...]
    today: date
    start: float
    stopped: Callable[[], bool]
    tried: list[str] = field(default_factory=list)
    sent: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    """What went out, or may have, without a usable answer."""
    left: str | None = None
    """The last request: None when it surely never left the Mac, else the words the daemon named."""
    seen: set[str] = field(default_factory=set)
    opened: set[str] = field(default_factory=set)
    ignored: set[str] = field(default_factory=set)
    reads: list[_Read] = field(default_factory=list)

    def _budget(self) -> None:
        if self.stopped() or self.model.clock() - self.start >= BUDGET_S:
            raise _Stop

    def _ask(self, ask: Ask, messages: list[dict[str, str]]) -> str:
        """Check the clock on reader retries and isolated rereads, too."""
        self._budget()
        try:
            return ask(messages)
        except Exception:
            if self.tried:
                raise _Stop from None
            raise

    def write(self) -> query.Lookup | None:
        """Never pass the daemon's expanded search, a source or a reader reply to the writer."""
        for _ in range(2):
            try:
                prompts = query.messages(self.texts, self.today, secrets.token_hex(8), self.tried)
                return query.parse_written(self._ask(self.model.write, prompts))
            except query.QueryError:
                continue
        return None

    def _request(self, request: dict[str, Any]) -> dict[str, Any]:
        """A daemon error can carry only a known, fixed code across this boundary."""
        self.left = None
        self._budget()
        try:
            reply = self.model.call(request)
        except (FileNotFoundError, ConnectionRefusedError, PermissionError):
            raise DaemonRefused from None  # no daemon took it
        except (OSError, ValueError):
            self.left = ""
            raise DaemonRefused from None
        self.left = ""
        if not isinstance(reply, dict):
            raise DaemonRefused
        if reply.get("ok") is not True:
            code, sent = reply.get("error"), reply.get("sent")
            self.left = sent if isinstance(sent, str) else None
            if reply.get("ok") is False and isinstance(code, str) and code in service.MESSAGES:
                raise DaemonRefused(code)
            raise DaemonRefused
        return reply

    @contextmanager
    def _shown(self, words: str, before: str = "") -> Iterator[None]:
        """Note a request that failed after it left, in the daemon's words or else in ``words``."""
        try:
            yield
        except DaemonRefused:
            if self.left is not None:
                self.failed.append(before + (self.left or words))
            raise

    def weather(self, item: query.Lookup) -> Found:
        """Weather is a single request and cannot lead to a search."""
        with self._shown(item.place or "your home town", "weather in "):
            data = self._request({"op": "weather", "place": item.place, "days": item.days})
            forecast = data.get("forecast")
            place = forecast.get("place") if isinstance(forecast, dict) else None
            if not isinstance(place, str) or not place.strip():
                raise DaemonRefused
        return Found(
            (f"weather in {place}",), (weather.SOURCE_URL,), forecast=forecast, settled=True
        )

    def _reader(self, prompts: list[dict[str, str]]) -> str:
        return self._ask(self.model.reader, prompts)

    def _read(self, question: str, pages: list[Page], *, opened: bool) -> sift.Sifted:
        """Save the exact source list, even if the full text invalidates an earlier snippet."""
        if not pages:
            return sift.Sifted()
        urls = tuple(page.url for page in pages)
        try:
            self._budget()
            answer = sift.sift(self._reader, question, pages)
        except Exception:  # noqa: BLE001 what was searched must still be shown
            self.reads.append(_Read(urls, sift.Sifted(unread=True), opened))
            raise _Stop from None
        self.ignored.update(urls[i - 1] for i in answer.ignored)
        self.reads.append(_Read(urls, answer, opened))
        return answer

    def _open(self, url: str, words: str) -> Page:
        """Do not accept a redirect or a page address supplied by a reader."""
        if search.safe_url(url) is None:
            raise DaemonRefused
        response = self._request({"op": "open", "url": url, "query": words})
        page = _page(response.get("page"))
        if page.url != url:
            raise DaemonRefused
        return page

    def links(self, links: Sequence[str]) -> None:
        """Use only the Owner's links and ask about each page separately."""
        failed: DaemonRefused | None = None
        for url in dict.fromkeys(links[:MAX_OPENED]):
            try:
                with self._shown("your link"):
                    page = self._open(url, "")
            except DaemonRefused as error:
                failed = failed or error
                continue
            if not self.sent:
                self.sent.append("your link")
            self._read(self.texts[-1], [page], opened=True)
        if not self.sent and failed is not None:
            raise failed

    def _search(self, item: query.Lookup) -> list[Page]:
        with self._shown(item.query):
            sent, pages = self._results(item)
        for page in pages:
            self.seen.add(page.url)
        self.tried.append(item.query)
        self.sent.append(sent)
        return pages

    def _results(self, item: query.Lookup) -> tuple[str, list[Page]]:
        """What was sent, and the pages that no earlier search gave."""
        result = self._request(
            {"op": "search", "query": item.query, "when": item.when, "near_home": item.near_home}
        )
        sent, raw = result.get("sent"), result.get("pages")
        if not isinstance(sent, str) or not sent.strip():
            raise DaemonRefused
        if not isinstance(raw, list) or len(raw) > reading.MAX_PAGES:
            raise DaemonRefused
        pages: dict[str, Page] = {}
        for entry in raw:
            page = _page(entry)
            if page.url not in self.seen:
                pages.setdefault(page.url, page)
        return sent, list(pages.values())

    def _follow(self, words: str, pages: list[Page], wanted: tuple[int, ...]) -> bool:
        """Count attempts, including refusals. The reader supplies only checked indexes."""
        attempts = 0
        for number in wanted:
            if attempts >= OPENED_PER_SEARCH or len(self.opened) >= MAX_OPENED:
                break
            url = pages[number - 1].url
            if url in self.ignored or url in self.opened:
                continue
            attempts += 1
            self.opened.add(url)
            try:
                page = self._open(url, words)
            except DaemonRefused:
                continue
            if self._read(words, [page], opened=True).settled:
                return True
        return False

    def searches(self, item: query.Lookup) -> None:
        """Only a fresh query written from the original Owner history may start a round."""
        while True:
            pages = self._search(item)
            result = self._read(item.query, pages, opened=False)
            if result.settled or self._follow(item.query, pages, result.open):
                return
            if len(self.tried) >= MAX_SEARCHES:
                return
            next_item = self.write()
            if next_item is None or next_item.kind != "search":
                return
            if next_item.query.casefold() in {words.casefold() for words in self.tried}:
                return
            item = next_item

    def result(self) -> Found:
        """Withdraw mixed answers when a previously clean source is later rejected."""
        urls, points = _citations(self.reads, self.ignored)
        retained = [batch for batch in self.reads if self.ignored.isdisjoint(batch.usable())]
        answers = tuple(text for batch in retained for text in batch.reply.answers)
        return Found(
            searched=tuple(dict.fromkeys([*self.sent, *self.failed])),
            urls=urls,
            answers=answers[-MAX_ANSWERS:],
            points=points,
            settled=any(batch.reply.settled for batch in retained),
            unread=bool(self.reads) and all(batch.reply.unread for batch in self.reads),
            ignored=len(self.ignored),
        )
