"""The 06:15 daily brief and weekly review jobs (spec 20.13): collect, render and file them.

The scheduler runs as root, so the job only reads ``personal.db`` (read-only; an absent database
gives an empty brief rather than being created with root's ownership) and writes the brief into
its own folder as ``daily-<date>.json`` and ``daily-<date>.md``. Brain reads the recent briefs
back through the scheduler's socket. Posting to ``#assistant`` waits for the Discord adapter.
Once the move's marker exists beside ``personal.db``, cases, obligations and leads come from the
vault service instead.
"""

import datetime as dt
import json
import os
import sqlite3
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from aiplatform.personal import vault_extras, vault_source
from aiplatform.personal.brief import Brief, collect
from aiplatform.personal.brief_inputs import Sources, gather
from aiplatform.personal.brief_render import plain_lines, render, summary
from aiplatform.personal.store import DEFAULT_PATH, Records, migrate
from aiplatform.personal.weekly import WeeklyReview, collect_weekly, render_weekly, weekly_summary
from aiplatform.vault import cutover
from aiplatform.vault.notes import Note

BRIEF_DIR = DEFAULT_PATH.parent / "briefs"
KEEP = 14
"""How many recent briefs Brain is sent."""


def open_read_only(path: Path) -> Records:
    """Return the records store at ``path`` read-only, or an empty in-memory one if it is absent.

    Args:
        path: Where ``personal.db`` lives.

    Returns:
        The store.
    """
    if path.exists():
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(":memory:")
        migrate(conn)
    conn.row_factory = sqlite3.Row
    return Records(conn)


def _write_pair(target: Path, data: dict[str, Any], markdown: str) -> None:
    """Write ``data`` as JSON at ``target`` and ``markdown`` beside it, each mode 0o640."""
    for path, text in ((target, json.dumps(data, indent=1)), (target.with_suffix(".md"), markdown)):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text)
        os.chmod(tmp, 0o640)
        tmp.replace(path)


def write_brief(brief: Brief, folder: Path) -> Path:
    """Write the brief as JSON and Markdown, each readable by owner and group only.

    Args:
        brief: The collected brief.
        folder: The briefs folder; created if missing.

    Returns:
        The JSON file's path.
    """
    folder.mkdir(mode=0o750, parents=True, exist_ok=True)
    data = {
        "id": f"daily-{brief.date}",
        "kind": "daily",
        "date": brief.date,
        "summary": summary(brief),
        "items": plain_lines(brief),
        "brief": asdict(brief),
    }
    target = folder / f"daily-{brief.date}.json"
    _write_pair(target, data, render(brief))
    return target


def write_weekly(review: WeeklyReview, folder: Path) -> Path:
    """Write the weekly review as JSON and Markdown, each readable by owner and group only.

    Args:
        review: The collected weekly review.
        folder: The briefs folder; created if missing.

    Returns:
        The JSON file's path.
    """
    folder.mkdir(mode=0o750, parents=True, exist_ok=True)
    data = {
        "id": f"weekly-{review.date}",
        "kind": "weekly",
        "date": review.date,
        "summary": weekly_summary(review),
        "items": [],
        "review": asdict(review),
    }
    target = folder / f"weekly-{review.date}.json"
    _write_pair(target, data, render_weekly(review))
    return target


def run_daily(  # noqa: PLR0913 -- the paths and three injected sources
    today: dt.date,
    *,
    db: Path = DEFAULT_PATH,
    folder: Path = BRIEF_DIR,
    sources: Sources | None = None,
    vault: Callable[[], tuple[Note, ...] | None] = vault_source.open_notes,
    extras: Callable[[dt.date], vault_extras.Extras | None] = vault_extras.fetch,
) -> str:
    """Collect, write and describe today's brief.

    Args:
        today: The brief's date in the Owner's time zone.
        db: ``personal.db``.
        folder: The briefs folder.
        sources: The gate and ``tasks.db`` for approvals, threads and away mode (decision 231);
            None reads neither, which gives a brief from ``personal.db`` alone.
        vault: Asks the vault service for the open notes; None from it means no answer. Only
            called after the move.
        extras: Asks the vault service for the reminders and warranty dates of that day; None from
            it means no answer. Only called after the move.

    Returns:
        The run's one-line outcome.
    """
    inputs = gather(today, sources or Sources(gate=None, tasks_db=None))
    moved = cutover.moved(db.parent / cutover.MARKER.name)
    records = open_read_only(db)
    try:
        if not moved:
            brief = collect(records, inputs)
        else:
            slim = vault_source.principals_only(records)
            try:
                brief = collect(slim, inputs)
                owner_row = slim.conn.execute(
                    "SELECT id, display_name FROM principals WHERE relationship = 'self'"
                ).fetchone()
                owner = (owner_row[0], owner_row[1])
            finally:
                slim.conn.close()
            brief = vault_source.add_notes(brief, vault(), today, owner)
            brief = vault_extras.add_nudges(brief, extras(today), owner)
    finally:
        records.conn.close()
    write_brief(brief, folder)
    return f"brief for {brief.date}: {summary(brief)}"


def run_weekly(
    today: dt.date,
    *,
    db: Path = DEFAULT_PATH,
    folder: Path = BRIEF_DIR,
    vault: Callable[[], tuple[Note, ...] | None] = vault_source.open_notes,
    extras: Callable[[dt.date], vault_extras.Extras | None] = vault_extras.fetch,
) -> str:
    """Collect, write and describe today's weekly review.

    Args:
        today: The review's date in the Owner's time zone.
        db: ``personal.db``.
        folder: The briefs folder.
        vault: Asks the vault service for the open notes; None from it means no answer. Only
            called after the move.
        extras: Asks the vault service for the reminders and warranty dates of that day; None from
            it means no answer. Only called after the move.

    Returns:
        The run's one-line outcome.
    """
    moved = cutover.moved(db.parent / cutover.MARKER.name)
    records = open_read_only(db)
    try:
        review = collect_weekly(records, today)
        if moved:
            review = vault_source.review_from_notes(review, vault(), today)
            review = vault_extras.with_renewals(review, extras(today))
    finally:
        records.conn.close()
    write_weekly(review, folder)
    return f"weekly review for {review.date}: {weekly_summary(review)}"


def recent(folder: Path = BRIEF_DIR, keep: int = KEEP) -> list[dict[str, Any]]:
    """Return the newest briefs' id, kind, date, summary and items, newest first.

    Args:
        folder: The briefs folder.
        keep: How many to return.

    Returns:
        One dict per brief; unreadable files are skipped.
    """
    found: list[dict[str, Any]] = []
    for path in sorted(
        [*folder.glob("daily-*.json"), *folder.glob("weekly-*.json")],
        key=lambda p: p.name.split("-", 1)[1],
        reverse=True,
    ):
        if len(found) >= keep:
            break
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            found.append({k: data.get(k) for k in ("id", "kind", "date", "summary", "items")})
    return found
