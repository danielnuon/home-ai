"""When Atlas looks for suggestions: 06:00, 12:30 and 17:30, Mac time (spec v2 section 15.2).

The queue supervisor calls :func:`due` at most once a minute. It puts one ``job: suggest`` spec in
the inbox per time. A look the Mac slept through is skipped, never made up. The spec holds no note
text: the job asks aivault itself. Standard library only.

Queue task ag15 writes the body; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

from datetime import datetime
from pathlib import Path
from typing import NoReturn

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    _ = root, now
    _not_written("ag15-suggest-times")
