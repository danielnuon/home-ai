"""Reading a set of results so that one planted page can't spoil the rest (spec v2 section 17.3).

Security-critical. A page with orders for an assistant is left out before a model sees it. When
the reader reports one anyway, everything it said is thrown away and each page is read by itself,
so a page can only ever speak for itself.

Queue task wl15 writes the body; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import NoReturn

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    _ = (ask, question, pages)
    _not_written("wl15")
