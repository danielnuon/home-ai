"""The queue's numbers for one week, for the tuning stage (spec v2 10, phase 3).

``metrics.jsonl`` and ``occupancy.jsonl`` hold every attempt and every minute; ``metrics_report``
and ``tuning`` can add them up, but nothing runs them. The queue calls :func:`write` once a week.
It keeps the figures as JSON, so later weeks can be compared, and writes a page that Brain already
shows with the queue's other review lists.

Queue tasks wn1 to wn3 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import json
import os
import stat
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, NoReturn

FOLDER = "weekly"
"""Folder in the queue folder with one ``<ISO year>-W<two-digit week>.json`` per week."""
PAGE = "REVIEW-weekly-numbers.md"
"""The page, in the queue folder. ``task_queue.review_lists`` exports every ``REVIEW-*.md``."""
MAX_BYTES = 8_000_000
"""How much of the end of each file is read; two weeks of attempts are far below it."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def tail_rows(path: Path) -> list[dict[str, Any]]:
    """The JSON objects at the end of a JSON-lines file.

    Args:
        path: The file.

    Returns:
        The objects in the last :data:`MAX_BYTES`, oldest first. The first line of a cut read is
        dropped, since it may be half a line. Lines that are not JSON objects are skipped. A
        missing, unreadable or linked file gives an empty list.
    """
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(handle, "rb") as file:
            facts = os.fstat(handle)
            if not stat.S_ISREG(facts.st_mode):
                return []
            cut = facts.st_size > MAX_BYTES
            file.seek(max(0, facts.st_size - MAX_BYTES))
            lines = file.read(MAX_BYTES).split(b"\n")
    except OSError:
        return []
    found = (_object(line) for line in (lines[1:] if cut else lines))
    return [row for row in found if row is not None]


def _object(line: bytes) -> dict[str, Any] | None:
    """The JSON object on one line, or None."""
    try:
        value = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def week_rows(
    rows: Sequence[Mapping[str, Any]], key: str, start: datetime, end: datetime
) -> list[Mapping[str, Any]]:
    """The rows whose time is in ``[start, end)``, in their order.

    Args:
        rows: The rows.
        key: The field with an ISO 8601 time. A row without a readable, timezone-aware one is left
            out.
        start: The first moment, timezone-aware.
        end: The moment after the last, timezone-aware.

    Returns:
        The rows of that window.
    """
    timed = ((row, _moment(row.get(key))) for row in rows)
    return [row for row, time in timed if time is not None and start <= time < end]


def _moment(value: object) -> datetime | None:
    """An ISO 8601 time with its zone, or None."""
    try:
        time = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return time if time is not None and time.utcoffset() is not None else None


def numbers(
    attempts: Sequence[Mapping[str, Any]],
    samples: Sequence[Mapping[str, Any]],
    closed: Sequence[Mapping[str, Any]],
    end: datetime,
) -> dict[str, Any]:
    """The figures of the seven days before ``end``, next to the seven before those.

    Args:
        attempts: Rows of ``metrics.jsonl`` (their time is ``time``).
        samples: Rows of ``occupancy.jsonl``.
        closed: Rows of ``main_heal.CLOSED`` (their time is ``closed``).
        end: The moment after the last, timezone-aware.

    Returns:
        ``version`` 1; ``end`` in ISO 8601; ``totals`` and ``totals_before``
        (``metrics_report.attempt_totals`` of each week); ``wall`` (``metrics_report.wall_summary``
        of the week's finite, non-negative ``wall_s`` that are numbers and no bool, or None when
        there are none); ``occupancy`` (``metrics_report.week_report`` with ``started`` the oldest
        sample's time and ``now`` ``end``, or None without samples or when it raises
        ``ValueError``); ``personas`` (``tuning.compare_windows`` of the two weeks); and ``heals``,
        the number of the week's closed cases per ``state``, sorted by state.
    """
    _ = attempts, samples, closed, end
    _not_written("wn2-numbers")


def page(figures: Mapping[str, Any]) -> str:
    """The figures as Markdown.

    ``# The week to <YYYY-MM-DD>``, then short ``##`` sections with one ``- `` line per figure:
    ``Attempts`` (total, built, failed, infrastructure, and the share built, each with the week
    before as ``(before: <n>)``), ``Time`` (median and 95th percentile minutes), ``Workers`` (the
    share of the active time in which work waited for more workers, as ``occupancy.gate_report``
    counts it, and whether the week was measured in full), ``Personas`` (per persona: attempts,
    share built, tokens, each with the week before) and ``Repairs of main``. The share built is
    of the built and failed attempts, in whole percent, as ``tuning`` counts it. A section
    without data says ``- No data yet``. An unnamed persona is ``no persona``. A share of nothing
    and tokens that were not all measured are ``-``.

    Args:
        figures: From :func:`numbers`.

    Returns:
        The Markdown, ending with one newline.
    """
    _ = figures
    _not_written("wn2-numbers")


def write(root: Path, now: datetime) -> bool:
    """Write last week's figures and page, once per ISO week.

    The week ends at the Monday 00:00 UTC on or before ``now``. The JSON's name is the ISO week
    of the day before that Monday. When that file exists nothing happens. Otherwise the page is
    written first and the JSON last, each through a temporary file in the same folder and
    ``os.replace``, so an interrupted run is done again.

    Args:
        root: The queue folder.
        now: The time, timezone-aware.

    Returns:
        True when it wrote.

    Raises:
        OSError: A write failed, or :data:`FOLDER` is a symbolic link.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, now
    _not_written("wn3-write-week")
