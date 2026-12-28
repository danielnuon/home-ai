"""Reading a set of results so that one planted page can't spoil the rest (spec v2 section 17.3).

Security-critical. A page with orders for an assistant is left out before a model sees it. When
the reader reports one anyway, everything it said is thrown away and each page is read by itself,
so a page can only ever speak for itself.

The docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from aiplatform.web_lookup import reading, screen
from aiplatform.web_lookup.reading import Page, Point

MAX_POINTS = 10


@dataclass(frozen=True)
class Sifted:
    """What was learned. Every number counts from 1 in the list `sift` was given."""

    answers: tuple[str, ...] = ()
    points: tuple[Point, ...] = ()
    open: tuple[int, ...] = ()
    """Results worth reading in full."""
    ignored: frozenset[int] = frozenset()
    """Results that held orders for an assistant. Nothing of theirs is in the other fields."""
    settled: bool = False
    unread: bool = False
    """The reader's replies didn't fit the form, so nothing is known about the results."""


def _screened(page: Page) -> Page | None:
    """Check the whole page and the title boundary that the reader actually sees."""
    # A comment opened in the title must not hide an instruction in the body.
    title = " ".join(screen.clean(page.title).split())
    text = screen.clean(page.text)
    if screen.aimed_at_assistant(f"{title}\n{text}"):
        return None
    # reading.messages shortens a title before it places the text on the next line.
    if len(title) > 200 and screen.aimed_at_assistant(f"{title[:200]}\n{text}"):
        return None
    return Page(page.url, title, text)


def _tainted(reply: reading.Reading) -> bool:
    """The reader's flag is one signal, even if the suspect words are in just one point."""
    return (
        reply.steering
        or screen.aimed_at_assistant(reply.answer)
        or any(screen.aimed_at_assistant(point.text) for point in reply.points)
    )


def _alone(
    ask: Callable[[list[dict[str, str]]], str],
    question: str,
    kept: dict[int, Page],
    ignored: set[int],
) -> Sifted:
    """Start over without carrying any part of the suspect reply into a new call."""
    answers: list[str] = []
    points: list[Point] = []
    wanted: list[int] = []
    settled = False
    for index, page in kept.items():
        reply = reading.read(ask, question, [page])
        if reply is None or _tainted(reply):
            ignored.add(index)
            continue
        answers.append(reply.answer)
        points.extend(Point(point.text, index) for point in reply.points)
        if reply.open:
            wanted.append(index)
        settled |= reply.settled
    return Sifted(
        answers=tuple(answers),
        points=tuple(points[:MAX_POINTS]),
        open=tuple(wanted),
        ignored=frozenset(ignored),
        settled=settled,
    )


def sift(
    ask: Callable[[list[dict[str, str]]], str], question: str, pages: Sequence[Page]
) -> Sifted:
    r"""Read at most ``reading.MAX_PAGES`` results; the rest are not looked at.

    1. A page is ignored when `screen.aimed_at_assistant` is True for ``title + "\n" + text``.
       With none left, only ``ignored`` is set and ``ask`` is not called.
    2. ``reading.read(ask, question, <the pages left>)``. None gives ``unread`` (and ``ignored``).
    3. The reading is **tainted** when ``steering`` is True or `screen.aimed_at_assistant` is True
       for its answer or any point. An untainted one is used as it is.
    4. A tainted reading is dropped whole. With one page, that page is ignored. With more, each is
       read alone, in order; a page whose own reading is tainted or None is ignored, and the other
       readings are put together: every answer, the points, ``settled`` when any is settled.
       ``open`` then holds the pages that asked to be opened.
    5. Numbers are turned back into those of the list given, and points past
       :data:`MAX_POINTS` are left out.

    An error from ``ask`` passes through.

    Args:
        ask: One model call without tools.
        question: What the reader is asked.
        pages: The results.

    Returns:
        What was learned.
    """
    kept: dict[int, Page] = {}
    ignored: set[int] = set()
    for index, page in enumerate(pages[: reading.MAX_PAGES], 1):
        visible = _screened(page)
        if visible is None:
            ignored.add(index)
        else:
            kept[index] = visible
    if not kept:
        return Sifted(ignored=frozenset(ignored))
    reply = reading.read(ask, question, list(kept.values()))
    if reply is None:
        return Sifted(ignored=frozenset(ignored), unread=True)
    if _tainted(reply):
        if len(kept) == 1:
            return Sifted(ignored=frozenset(ignored.union(kept)))
        return _alone(ask, question, kept, ignored)

    # The reader checked every number against the compact list it received.
    original = tuple(kept)
    return Sifted(
        answers=(reply.answer,),
        points=tuple(Point(p.text, original[p.source - 1]) for p in reply.points[:MAX_POINTS]),
        open=tuple(original[number - 1] for number in reply.open),
        ignored=frozenset(ignored),
        settled=reply.settled,
    )
