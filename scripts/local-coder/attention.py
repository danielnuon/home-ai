"""What the Owner should be told about the factory, for Brain's Today page (spec v2 9.3.7).

The queue adds these rows to its export (``queue.json``), and Brain shows them as alerts. Each
row comes from a file another part already writes: the heal case of ``main``, the time of its last
look, the last check of an install, and the work items. Titles and details are fixed words here or a
note Brain already gets; no log, no command output and no path goes out.

Queue tasks at1 and at2 write the bodies; the docstrings and constants are the contract (pinned
in ``test_factory_contracts.py``). This file is a protected path.
"""

import contextlib
import datetime as dt
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import main_heal
import replay_items
import work_items

LIMIT = 20
"""Most rows in one export."""
SILENT_FOR = timedelta(hours=6)
"""How long the factory pass may go without a look at ``main`` that worked."""
TEXTS = {
    "fix": (
        "Main's checks are failing",
        "A fix is being built. It waits for your merge, because nothing merges by itself "
        "while main is red.",
    ),
    "parked": (
        "Main's checks are failing",
        "The system could not repair them, or they never finished. Nothing merges by itself "
        "until they pass.",
    ),
    "silent": (
        "Main isn't being watched",
        "The factory pass has not been able to check main for six hours, so nothing merges by "
        "itself. Its log on the Mac says why.",
    ),
    "install": ("The installed release needs a look", ""),
    "item": ("A request is stuck", ""),
}
"""Title and detail by what happened; an empty detail is filled from the source."""


def _row(kind: str, row_id: str, since: str, page: str, detail: str = "") -> dict[str, str]:
    """One row with the title of ``kind``, and its detail unless another is given."""
    title, fixed = TEXTS[kind]
    return {"id": row_id, "title": title, "detail": detail or fixed, "since": since, "page": page}


def main_rows(
    case: Mapping[str, Any] | None, checked: datetime | None, now: datetime
) -> list[dict[str, str]]:
    """The rows about ``main``, at most one of each kind.

    A ``case`` whose ``step`` is ``"fix"`` or ``"parked"`` gives a row: ``id``
    ``"main-<first 12 digits of first>-<step>-<since as YYYYMMDDHHMM, in UTC>"``, so an alert the
    Owner dismissed hides neither the next step nor a later case, and ``since`` its ``since``.
    When ``checked`` is more than :data:`SILENT_FOR` before ``now``, a row follows with ``id``
    ``"silent-<checked as YYYYMMDD, in UTC>"`` and ``since`` ``checked`` in ISO 8601. ``title``
    and ``detail`` come from :data:`TEXTS`; ``page`` is ``"jobs"``.

    Args:
        case: ``main_heal.read_case``.
        checked: When the last look that worked was, or the factory was switched on if that is
            later; timezone-aware. None when that isn't known.
        now: The time, timezone-aware.

    Returns:
        Rows with exactly ``id``, ``title``, ``detail``, ``since`` and ``page``.
    """
    found = []
    if case is not None and case["step"] in {"fix", "parked"}:
        began = datetime.fromisoformat(case["since"]).astimezone(dt.UTC)
        case_id = f"main-{case['first'][:12]}-{case['step']}-{began:%Y%m%d%H%M}"
        found.append(_row(case["step"], case_id, case["since"], "jobs"))
    if checked is not None and now - checked > SILENT_FOR:
        silent_id = f"silent-{checked.astimezone(dt.UTC):%Y%m%d}"
        found.append(_row("silent", silent_id, checked.isoformat(), "jobs"))
    return found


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
    import validator

    problems = validation.get("failures")
    if validation.get("ok") is True or not isinstance(problems, list) or not problems:
        return None
    if not all(isinstance(line, str) for line in problems):
        return None
    first = problems[0]
    commit, page = "[0-9a-f]{12}", "/[a-z0-9/_-]{0,127}"
    known = (
        "installed commit unknown"
        f"|installed {commit} is not main {commit}"
        f"|page {page} (?:is not in Brain|shows as not built)"
    )
    detail = "The check after the install failed."
    if re.fullmatch(known, first):
        detail = first[0].upper() + first[1:] + "."
    return _row("install", f"install-{validator.signature(first)}", since, "updates", detail)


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
    found = []
    for item in items:
        if item["state"] == "parked":
            reason = hashlib.sha256(item["note"].encode()).hexdigest()[:8]
            item_id, detail = f"item-{item['id']}-{reason}", f"{item['id']}: {item['note']}"
            found.append(_row("item", item_id, item["updated"], "jobs", detail))
    return found


def rows(root: Path, now: datetime) -> list[dict[str, str]]:
    """Every row for the export, at most :data:`LIMIT`.

    In this order: :func:`main_rows`, only while ``main_heal.SWITCH`` is a regular file and no
    link, of ``main_heal.read_case(root)`` and the newer modification time of ``main_heal.SWITCH``
    and ``main_heal.CHECKED`` (which may not exist: with a wrong token no look ever works);
    :func:`install_row` of ``validation.json`` with its modification time in UTC;
    :func:`item_rows` of ``work_items.view(root)``. ``validation.json`` is read with
    ``work_items.read_file``, which refuses links and large files. A source that is missing,
    unreadable or malformed gives no row and never stops the others: this runs inside the queue's
    export.

    Args:
        root: The queue folder.
        now: The time, timezone-aware.

    Returns:
        The rows.
    """
    found: list[dict[str, str]] = []
    try:
        switch = root / main_heal.SWITCH
        if switch.is_file() and not switch.is_symlink():
            case = main_heal.read_case(root)
            switch_time = datetime.fromtimestamp(switch.stat().st_mtime, tz=dt.UTC)
            checked: datetime | None = None
            checked_path = root / main_heal.CHECKED
            if checked_path.is_file() and not checked_path.is_symlink():
                checked = datetime.fromtimestamp(checked_path.stat().st_mtime, tz=dt.UTC)
            newer = switch_time if checked is None else max(switch_time, checked)
            found.extend(main_rows(case, newer, now))
    except Exception:  # noqa: BLE001
        pass
    try:
        val_text = work_items.read_file(root / "validation.json")
        if val_text is not None:
            val = json.loads(val_text)
            val_path = root / "validation.json"
            since = datetime.fromtimestamp(val_path.stat().st_mtime, tz=dt.UTC).isoformat()
            row = install_row(val, since)
            if row is not None:
                found.append(row)
    except Exception:  # noqa: BLE001
        pass
    with contextlib.suppress(Exception):
        shown = [i for i in work_items.view(root) if not replay_items.is_replay(i["id"])]
        found.extend(item_rows(shown))
    return found[:LIMIT]
