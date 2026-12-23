"""What the Owner should be told about the factory, for Brain's Today page (spec v2 9.3.7).

The queue adds these rows to its export (``queue.json``), and Brain shows them as alerts. Each
row comes from a file another part already writes: the heal case of ``main``, its closed cases,
the last check of an install, and the work items. Titles and details are fixed words here or a
note Brain already gets; no log, no command output and no path goes out.

Queue tasks at1 and at2 write the bodies; the docstrings and constants are the contract (pinned
in ``test_factory_contracts.py``). This file is a protected path.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn

LIMIT = 20
"""Most rows in one export."""
UNDONE_FOR = timedelta(days=7)
"""How long an undone merge is mentioned."""
TEXTS = {
    "fix": (
        "Main's checks are failing",
        "A fix is being built. It waits for your merge, because nothing merges by itself "
        "while main is red.",
    ),
    "parked": (
        "Main's checks are failing",
        "The system could not repair them. Nothing merges by itself until they pass.",
    ),
    "undone": (
        "A merged change was undone",
        "Main's checks failed after it. Ask for the change again if you still want it.",
    ),
    "install": ("The installed release needs a look", ""),
    "item": ("A request is stuck", ""),
}
"""Title and detail by what happened; an empty detail is filled from the source."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def main_rows(
    case: Mapping[str, Any] | None, closed: Sequence[Mapping[str, Any]], now: datetime
) -> list[dict[str, str]]:
    """The rows about ``main``.

    A ``case`` whose ``step`` is ``"fix"`` or ``"parked"`` gives one row: ``id``
    ``"main-<first 12 digits of first>-<step>"``, so an alert the Owner dismissed comes back
    when the case parks, and ``since`` its ``opened``. Then every closed case with ``reverted``
    True whose ``closed`` time is less than :data:`UNDONE_FOR` before ``now``, newest first:
    ``id`` ``"undone-<first 12 digits of first>"``, ``since`` its ``closed``. ``title`` and
    ``detail`` come from :data:`TEXTS`; ``page`` is ``"jobs"``. A closed case with a missing or
    unreadable field is skipped.

    Args:
        case: ``main_heal.read_case``.
        closed: The decoded lines of ``main_heal.CLOSED``, oldest first.
        now: The time, timezone-aware.

    Returns:
        Rows with exactly ``id``, ``title``, ``detail``, ``since`` and ``page``.
    """
    _ = case, closed, now
    _not_written("at1-attention-rows")


def install_row(validation: Mapping[str, Any], since: str) -> dict[str, str] | None:
    """The row about a release that did not pass ``validator``, or None.

    None when ``ok`` is True, or ``failures`` is not a non-empty list of strings. Otherwise
    ``id`` is ``"install-<validator.signature(first failure)>"``, ``page`` is ``"updates"`` and
    ``detail`` is the first failure with a capital first letter and a full stop, but only when it
    has one of the shapes ``validator.failures`` writes, matched in full with ``[0-9a-f]{12}`` for
    a commit and ``/[a-z0-9/_-]{0,127}`` for a page. Any other text gives ``"The check after the
    install failed."``.

    Args:
        validation: The object in ``queue/validation.json``.
        since: When it was written, ISO 8601.

    Returns:
        A row shaped like :func:`main_rows`'s, or None.
    """
    _ = validation, since
    _not_written("at1-attention-rows")


def item_rows(items: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """One row per stuck work item, in the order given.

    Items whose ``state`` is ``"parked"``: ``id`` ``"item-<item id>-<8 hex digits>"`` with the
    start of the sha256 of the note, so another reason is another alert; ``detail``
    ``"<item id>: <note>"``; ``since`` its ``updated``; ``page`` ``"jobs"``.

    Args:
        items: ``work_items.view``.

    Returns:
        The rows.
    """
    _ = items
    _not_written("at1-attention-rows")


def rows(root: Path, now: datetime) -> list[dict[str, str]]:
    """Every row for the export, at most :data:`LIMIT`.

    In this order: :func:`main_rows` of ``main_heal.read_case(root)`` and the last 200 lines of
    ``main_heal.CLOSED`` that are JSON objects; :func:`install_row` of ``validation.json`` with
    its modification time in UTC; :func:`item_rows` of ``work_items.view(root)``. Files are read
    with ``work_items.read_file``, which refuses links and large files; for
    ``main_heal.CLOSED``, which may grow, the last 65,536 bytes of a regular file that is no
    link. A source that is missing, unreadable or malformed gives no row and never stops the
    others: this runs inside the queue's export.

    Args:
        root: The queue folder.
        now: The time, timezone-aware.

    Returns:
        The rows.
    """
    _ = root, now
    _not_written("at2-attention-export")
