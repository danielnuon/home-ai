"""When Atlas looks for suggestions: 06:00, 12:30 and 17:30, Mac time (spec v2 section 15.2).

The queue supervisor calls :func:`due` at most once a minute. It puts one ``job: suggest`` spec in
the inbox per time. A look the Mac slept through is skipped, never made up. The spec holds no note
text: the job asks aivault itself. Standard library only.

Queue task ag15 writes the body; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import contextlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

STATE = "suggest.json"
"""In the queue's folder: ``{"version": 1, "last": "<id>"}``."""
TIMES = ((6, 0), (12, 30), (17, 30))
GRACE_MINUTES = 60
"""How late a look may start."""
SPEC = """\
---
id: {id}
job: suggest
persona: po-1-atlas
data_class: internal
title: Look for suggestions
kind: job
risk: R0
priority: 3
minutes: 10
max_attempts: 1
---
# Look for suggestions

## Instructions
Look through the notes aivault picks and suggest at most three changes.
"""


def _read_state(root: Path) -> str | None:
    """Read the last id from the state file, or None if missing/invalid.

    Args:
        root: The queue's folder.

    Returns:
        The last id string, or None.
    """
    state_path = root / STATE
    try:
        text = state_path.read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    last = data.get("last")
    if not isinstance(last, str):
        return None
    return last


def _write_state(root: Path, last_id: str) -> None:
    """Atomically write the state file through a temp file and os.replace.

    Args:
        root: The queue's folder.
        last_id: The id to record as last.

    Raises:
        OSError: If writing fails.
    """
    state_path = root / STATE
    fd, tmp_path = tempfile.mkstemp(dir=str(root))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "last": last_id}, f)
        os.replace(tmp_path, state_path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise


def _write_spec(root: Path, id_: str, spec_text: str) -> None:
    """Atomically write the spec file through a temp file and os.replace.

    Args:
        root: The queue's folder.
        id_: The spec id.
        spec_text: The spec text with id filled in.

    Raises:
        OSError: If writing fails.
    """
    inbox = root / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    spec_path = inbox / f"{id_}.md"
    fd, tmp_path = tempfile.mkstemp(dir=str(root))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(spec_text)
        os.replace(tmp_path, spec_path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise


def due(root: Path, now: datetime) -> str:
    """Queue the look whose time has come, once.

    The time is the latest of :data:`TIMES` today that is not after ``now``, and at most
    :data:`GRACE_MINUTES` minutes ago; without one nothing happens. Its id is
    ``suggest-<YYYY-MM-DD>-<HHMM>``. When :data:`STATE` already names that id nothing happens; a
    missing, unreadable or odd state counts as empty.

    The state is written first and the spec second, both through a temporary file in ``root`` and
    ``os.replace``, so a crash in between skips a look and never repeats one.

    Args:
        root: The queue's folder; the spec goes to ``inbox/<id>.md``.
        now: The Mac's local time, without a time zone.

    Returns:
        The id, or ``""`` when nothing was queued.

    Raises:
        OSError: The state or the spec can't be written.
    """  # noqa: DOC502 the queue task writing the body raises it
    # Find the latest time that is not after now and within GRACE_MINUTES
    candidate_time = None
    for hour, minute in TIMES:
        t = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if t <= now and (now - t).total_seconds() <= GRACE_MINUTES * 60:
            candidate_time = t

    if candidate_time is None:
        return ""

    date_str = candidate_time.strftime("%Y-%m-%d")
    time_str = candidate_time.strftime("%H%M")
    id_ = f"suggest-{date_str}-{time_str}"

    # Check if already queued
    last_id = _read_state(root)
    if last_id == id_:
        return ""

    # Write state first
    _write_state(root, id_)

    # Write spec second
    spec_text = SPEC.format(id=id_)
    _write_spec(root, id_, spec_text)

    return id_
