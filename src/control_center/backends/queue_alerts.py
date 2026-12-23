"""Today's alerts on the installed Brain, from the queue's export (spec v2 9.3.7).

The queue writes what needs the Owner as ``attention`` rows in ``queue.json`` (``attention.py`` in
the factory's scripts). An alert is open for as long as the queue reports it. What the Owner did
with it, acknowledged or snoozed, is kept in Brain's own file, so it survives a restart. Brain
changes nothing in the queue.

Queue tasks at3 and at4 write the bodies; the docstrings and constants are the contract (pinned in
``tests/aiplatform/test_pivot_contracts.py``).
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import NoReturn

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    _ = raw
    _not_written("at3-queue-alerts")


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

    def alerts(self) -> list[Alert]:
        """The open alerts: reported now, not acknowledged, and no snooze running.

        An export that is missing, unreadable or older in shape gives an empty list; the Jobs page
        already says when the queue stopped reporting. An unreadable store counts as empty, so an
        alert is shown twice rather than lost.
        """
        _not_written("at3-queue-alerts")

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
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = alert_id, action
        _not_written("at3-queue-alerts")
