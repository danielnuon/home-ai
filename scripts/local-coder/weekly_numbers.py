"""The queue's numbers for one week, for the tuning stage (spec v2 10, phase 3).

``metrics.jsonl`` and ``occupancy.jsonl`` hold every attempt and every minute; ``metrics_report``
and ``tuning`` can add them up, but nothing runs them. The queue calls :func:`write` once a week.
It keeps the figures as JSON, so later weeks can be compared, and writes a page that Brain already
shows with the queue's other review lists.

Queue tasks wn1 to wn3 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import datetime as dt
import json
import math
import os
import stat
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

FOLDER = "weekly"
"""Folder in the queue folder with one ``<ISO year>-W<two-digit week>.json`` per week."""
PAGE = "REVIEW-weekly-numbers.md"
"""The page, in the queue folder. ``task_queue.review_lists`` exports every ``REVIEW-*.md``."""
MAX_BYTES = 8_000_000
"""How much of the end of each file is read; two weeks of attempts are far below it."""


def _tail(path: Path) -> bytes:
    """The last ``MAX_BYTES`` of the file, or ``b""`` on error.

    Opens the file with ``O_RDONLY | O_NOFOLLOW | O_NONBLOCK``. Rejects non-regular
    files before wrapping. Guarantees exactly one ``os.close`` in a ``finally``.
    Drops the first line when the file exceeds :data:`MAX_BYTES`.
    Returns ``b""`` on ``OSError``.

    Args:
        path: The file.

    Returns:
        The last :data:`MAX_BYTES` bytes with the first line dropped if the file
        was larger than :data:`MAX_BYTES`, or ``b""`` on error.
    """
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return b""
    try:
        file = os.fdopen(handle, "rb", closefd=False)
    except OSError:
        os.close(handle)
        return b""
    try:
        facts = os.fstat(handle)
        if not stat.S_ISREG(facts.st_mode):
            return b""
        cut = facts.st_size > MAX_BYTES
        file.seek(max(0, facts.st_size - MAX_BYTES))
        data = file.read(MAX_BYTES)
        if cut:
            idx = data.find(b"\n")
            if idx != -1:
                data = data[idx + 1 :]
        return data
    finally:
        file.close()
        os.close(handle)


def tail_rows(path: Path) -> list[dict[str, Any]]:
    """The JSON objects at the end of a JSON-lines file.

    Args:
        path: The file.

    Returns:
        The objects in the last :data:`MAX_BYTES`, oldest first. The first line of a cut read is
        dropped, since it may be half a line. Lines that are not JSON objects are skipped. A
        missing, unreadable or linked file gives an empty list.
    """
    data = _tail(path)
    lines = data.split(b"\n")
    found = (_object(line) for line in lines)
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
    except (ValueError, OverflowError):
        return None
    if time is None or time.utcoffset() is None:
        return None
    try:
        return time.astimezone(dt.UTC)
    except OverflowError:
        return None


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
    import metrics_report
    import tuning

    start = end - timedelta(days=7)
    week = week_rows(attempts, "time", start, end)
    before = week_rows(attempts, "time", start - timedelta(days=7), start)
    wall = [row["wall_s"] for row in week if _seconds(row.get("wall_s"))]
    ends = [row.get("state") for row in week_rows(closed, "closed", start, end)]
    week_clean: list[Mapping[str, Any]] = []
    for row in week:
        if _seconds(row.get("wall_s")):
            week_clean.append(row)
        else:
            week_clean.append({**row, "wall_s": None})
    before_clean: list[Mapping[str, Any]] = []
    for row in before:
        if _seconds(row.get("wall_s")):
            before_clean.append(row)
        else:
            before_clean.append({**row, "wall_s": None})
    return {
        "version": 1,
        "end": end.isoformat(),
        "totals": metrics_report.attempt_totals(week_clean),
        "totals_before": metrics_report.attempt_totals(before_clean),
        "wall": metrics_report.wall_summary(wall) if wall else None,
        "occupancy": _occupancy(samples, end),
        "personas": tuning.compare_windows(before, week),
        "heals": dict(sorted(Counter(state for state in ends if isinstance(state, str)).items())),
    }


def _seconds(value: object) -> bool:
    """Whether a value is a length of time."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    if value < 0 or value > 2**63 - 1:
        return False
    return math.isfinite(value)


def _occupancy(samples: Sequence[Mapping[str, Any]], end: datetime) -> dict[str, object] | None:
    """How busy the queue was in the week before ``end``, or None when that isn't known."""
    import metrics_report

    filtered = []
    for row in samples:
        time = _moment(row.get("time"))
        if time is not None:
            filtered.append(row)
        else:
            filtered.append({**row, "time": None})
    times = [time for time in (_moment(row.get("time")) for row in filtered) if time is not None]
    if not times:
        return None
    try:
        return metrics_report.week_report(filtered, started=min(times), now=end)
    except (ValueError, OverflowError):
        return None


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
    sections = {
        "Attempts": _attempts(figures["totals"], figures["totals_before"]),
        "Time": _time(figures["wall"]),
        "Workers": _workers(figures["occupancy"]),
        "Personas": [_persona(row) for row in figures["personas"]],
        "Repairs of main": [f"{state}: {count}" for state, count in figures["heals"].items()],
    }
    parts = [f"# The week to {figures['end'][:10]}\n"]
    for name, lines in sections.items():
        parts.append(f"## {name}\n\n" + "".join(f"- {line}\n" for line in lines or ["No data yet"]))
    return "\n".join(parts)


def _percent(part: float, whole: float) -> str:
    """A share in whole percent, or a dash when there is nothing to share."""
    return f"{round(100 * part / whole)}%" if whole else "-"


def _beside(now: object, before: object) -> str:
    """A figure with the week before."""
    return f"{now} (before: {before})"


def _attempts(now: Mapping[str, Any], before: Mapping[str, Any]) -> list[str]:
    """The lines about all attempts."""
    if not now["attempts"] and not before["attempts"]:
        return []
    names = {"attempts": "Total", "review": "Built", "failed": "Failed", "infra": "Infrastructure"}
    lines = [f"{name}: {_beside(now[key], before[key])}" for key, name in names.items()]
    built = [_percent(week["review"], week["review"] + week["failed"]) for week in (now, before)]
    return [*lines, f"Share built: {_beside(*built)}"]


def _time(wall: Mapping[str, Any] | None) -> list[str]:
    """The lines about how long an attempt took."""
    if wall is None:
        return []
    names = {"median_s": "Median", "p95_s": "95th percentile"}
    return [f"{name}: {wall[key] / 60:.1f} minutes" for key, name in names.items()]


def _workers(occupancy: Mapping[str, Any] | None) -> list[str]:
    """The lines about how much work waited."""
    if occupancy is None or not occupancy["active"]:
        return []
    waited = _percent(occupancy["busy"], occupancy["active"])
    measured = "yes" if occupancy["complete"] else "no"
    return [f"Work waited for more workers: {waited} of the time", f"Whole week: {measured}"]


def _persona(row: Mapping[str, Any]) -> str:
    """The line about one persona."""
    name = "no persona" if row["persona"] == "unspecified" else row["persona"]
    attempts, share, tokens = (
        [row[f"{week}_{key}"] for week in ("after", "before")]
        for key in ("attempts", "pass_pct", "tokens")
    )
    built = _beside(*("-" if value is None else f"{round(value)}%" for value in share))
    used = _beside(*("-" if value is None else value for value in tokens))
    return f"{name}: {_beside(*attempts)} attempts, {built} built, {used} tokens"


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
    """
    import main_heal
    import reviewer_rate
    import seeded_review
    import work_items

    today = now.astimezone(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    end = today - timedelta(days=today.weekday())
    folder = root / FOLDER
    if folder.is_symlink():
        raise OSError(f"{FOLDER} is a symbolic link")
    file = folder / f"{end - timedelta(days=1):%G-W%V}.json"
    if file.exists():
        return False
    attempts, samples, closed = (
        tail_rows(root / name) for name in ("metrics.jsonl", "occupancy.jsonl", main_heal.CLOSED)
    )
    figures = numbers(attempts, samples, closed, end)
    text = _tail(root / seeded_review.RESULTS_FILE).decode("utf-8", errors="replace")
    figures["reviewer"] = reviewer_rate.figures(text, end.date())
    text = json.dumps(figures, indent=2, allow_nan=False) + "\n"
    folder.mkdir(exist_ok=True)
    work_items.write_file(
        root / PAGE, page(figures) + "\n" + reviewer_rate.section(figures["reviewer"])
    )
    work_items.write_file(file, text)
    return True
