"""Today's alerts on the installed Brain, from the queue's export (spec v2 9.3.7).

The queue writes what needs the Owner as ``attention`` rows in ``queue.json`` (``attention.py`` in
the factory's scripts). An alert is open for as long as the queue reports it. What the Owner did
with it, acknowledged or snoozed, is kept in Brain's own file, so it survives a restart. Brain
changes nothing in the queue.

Queue tasks at3 and at4 write the bodies; the docstrings and constants are the contract (pinned in
``tests/aiplatform/test_pivot_contracts.py``).
"""

import contextlib
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from control_center.backends.errors import NotFoundError
from control_center.backends.local_queue import read_export
from control_center.contract.common import StatusLabel
from control_center.contract.today import Alert, AlertAction

STORE = Path("/var/lib/aiplatform/portal/alerts.json")
"""``{"version": 1, "alerts": {"<id>": {"state": "acknowledged"}}}``; a snoozed one has ``state``
``"snoozed"`` and ``until`` (ISO 8601). Mode 600."""
SNOOZE = timedelta(hours=4)
"""The same as the button says."""
LIMIT = 20
"""Most alerts shown."""
PAGES = {"jobs": "/agents", "updates": "/updates"}
"""The Brain page behind each ``page`` the queue may name."""


_FIELDS = {"id", "title", "detail", "since", "page"}


def _time(value: object) -> datetime | None:
    """An ISO 8601 time with a zone, or None."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.utcoffset() is not None else None


def _alert(row: object) -> Alert | None:
    """One row as an open alert, or None when anything about it is off."""
    if not isinstance(row, dict) or set(row) != _FIELDS:
        return None
    if not all(isinstance(value, str) for value in row.values()):
        return None
    raised = _time(row["since"])
    title = row["title"]
    words = 1 <= len(title) <= 80 and title.isprintable() and len(row["detail"]) <= 400
    # Half of a surrogate pair can't be sent as UTF-8, so it would break the whole answer.
    words = words and not re.search(r"[\ud800-\udfff]", row["detail"])
    known = re.fullmatch("[a-z0-9][a-z0-9-]{0,79}", row["id"]) and row["page"] in PAGES
    if raised is None or not words or not known:
        return None
    return Alert(
        id=row["id"],
        title=title,
        detail=row["detail"],
        status=StatusLabel(status="attention", label="Needs a look"),
        href=PAGES[row["page"]],
        raised_at=raised,
        state="open",
    )


def _load(path: Path) -> object:
    """A JSON file's content; None when it is missing, a link, too large or damaged."""
    try:
        return json.loads(read_export(path))
    except (OSError, ValueError, RecursionError):
        return None


def _kept(raw: object) -> dict[str, dict[str, str]]:
    """The store's entries that have the documented shape."""
    if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw.get("version") != 1:
        return {}
    alerts = raw.get("alerts")
    if not isinstance(alerts, dict):
        return {}
    return {key: entry for key, entry in alerts.items() if _is_entry(entry)}


def _is_entry(entry: object) -> bool:
    """Whether a store entry is an acknowledgement or a snooze with its end."""
    if not isinstance(entry, dict):
        return False
    if entry.get("state") == "snoozed":
        return set(entry) == {"state", "until"} and _time(entry["until"]) is not None
    return entry == {"state": "acknowledged"}


def read_rows(raw: object) -> list[Alert]:
    """The alerts in an export, each open.

    A row needs exactly the string fields ``id`` (``[a-z0-9][a-z0-9-]{0,79}`` in full), ``title``
    (1 to 80 printable characters), ``detail`` (0 to 400), ``since`` (an ISO 8601 time with a
    zone) and ``page`` (a key of :data:`PAGES`). Any other row is skipped, and so is a second row
    with the same id. ``status`` is ``attention`` with the label ``"Needs a look"``.

    Args:
        raw: The export, decoded; its ``attention`` holds the rows.

    Returns:
        At most :data:`LIMIT` alerts, oldest ``raised_at`` first. Empty when ``raw`` is not an
        object or has no such list.
    """
    rows = raw.get("attention") if isinstance(raw, dict) else None
    found: dict[str, Alert] = {}
    for row in rows if isinstance(rows, list) else []:
        alert = _alert(row)
        if alert is not None:
            found.setdefault(alert.id, alert)
    return sorted(found.values(), key=lambda alert: alert.raised_at)[:LIMIT]


class QueueAlerts:
    """The queue's alerts with what the Owner did about them."""

    def __init__(self, export: Path, store: Path, clock: Callable[[], datetime]) -> None:
        """Read ``export``, keep the Owner's actions in ``store``.

        Args:
            export: The queue's ``queue.json``.
            store: Brain's own file (:data:`STORE`).
            clock: The time, timezone-aware.
        """
        self._export = export
        self._store = store
        self._clock = clock
        self._lock = threading.Lock()

    def alerts(self) -> list[Alert]:
        """The open alerts: reported now, not acknowledged, and no snooze running.

        An export that is missing, unreadable or older in shape gives an empty list; the Jobs page
        already says when the queue stopped reporting. An unreadable store counts as empty, so an
        alert is shown twice rather than lost.
        """
        kept = _kept(_load(self._store))
        return [alert for alert in read_rows(_load(self._export)) if not self._away(kept, alert.id)]

    def _away(self, kept: dict[str, dict[str, str]], alert_id: str) -> bool:
        """Whether the Owner put this alert aside and it still is."""
        entry = kept.get(alert_id)
        if entry is None:
            return False
        until = _time(entry.get("until"))
        return until is None or until > self._clock()

    def act(self, alert_id: str, action: AlertAction) -> Alert:
        """Acknowledge, snooze for :data:`SNOOZE`, or reopen one alert the queue reports now.

        The store is written through a temporary file with mode 600 and ``os.replace``, under a
        lock, and keeps only ids the export still reports, so it can't grow.

        Args:
            alert_id: The alert.
            action: What to do.

        Returns:
            The alert in its new state.

        Raises:
            NotFoundError: The queue reports no such alert. ``"That alert no longer exists."``
        """
        with self._lock:
            reported = {alert.id: alert for alert in read_rows(_load(self._export))}
            if alert_id not in reported:
                raise NotFoundError("That alert no longer exists.")
            kept = {k: v for k, v in _kept(_load(self._store)).items() if k in reported}
            kept.pop(alert_id, None)
            changed = reported[alert_id]
            if action.action == "acknowledge":
                kept[alert_id] = {"state": "acknowledged"}
                changed = changed.model_copy(update={"state": "acknowledged"})
            elif action.action == "snooze":
                until = self._clock() + SNOOZE
                kept[alert_id] = {"state": "snoozed", "until": until.isoformat()}
                changed = changed.model_copy(update={"state": "snoozed", "snoozed_until": until})
            self._save(kept)
        return changed

    def _save(self, kept: dict[str, dict[str, str]]) -> None:
        """Replace the store whole; ``mkstemp`` makes the new file with mode 600."""
        handle, name = tempfile.mkstemp(dir=self._store.parent, prefix=".alerts-")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump({"version": 1, "alerts": kept}, out)
            os.replace(name, self._store)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(name)
            raise
