"""Verify the store version check rejects non-integer values (at3b).

The local Brain alert store must only accept version 1 as a plain integer;
boolean true, float 1.0, string "1", missing version, and wrong numbers
must all be treated as damaged so the alerts remain visible.
"""

import datetime as dt
import json
from pathlib import Path

from control_center.backends.queue_alerts import QueueAlerts
from control_center.contract.today import AlertAction

NOON = dt.datetime(2026, 1, 5, 12, tzinfo=dt.UTC)

GONE = {"state": "acknowledged"}


def _row(alert_id: str = "idea-1") -> dict:
    """A row the queue may write."""
    return {
        "id": alert_id,
        "title": "Work stopped",
        "detail": "Two tries failed.",
        "since": "2026-01-05T09:00:00+00:00",
        "page": "jobs",
    }


class _Desk:
    """Alerts on made-up files, with a clock the test moves."""

    def __init__(self, folder: Path) -> None:
        """Use ``folder`` for both files."""
        self.export = folder / "queue.json"
        self.store = folder / "alerts.json"
        self.now = NOON
        self.report("idea-1", "idea-2")

    def report(self, *ids: str) -> None:
        """Have the queue report these ids and no others."""
        self.export.write_text(json.dumps({"attention": [_row(name) for name in ids]}))

    def alerts(self) -> QueueAlerts:
        """A new object on the same files, as after a restart."""
        return QueueAlerts(self.export, self.store, lambda: self.now)

    def shown(self) -> list[str]:
        """The ids on Today."""
        return [alert.id for alert in self.alerts().alerts()]

    def act(self, alert_id: str, action: str) -> None:
        """Do one thing to one alert."""
        self.alerts().act(alert_id, AlertAction(action=action))


def _make_bad_store(tmp_path: Path, version: object) -> _Desk:
    """Return a desk with a store containing the given version value."""
    desk = _Desk(tmp_path)
    store_data = {"version": version, "alerts": {"idea-1": GONE}}
    desk.store.write_text(json.dumps(store_data))
    return desk


def _make_missing_version_store(tmp_path: Path) -> _Desk:
    """Return a desk with a store missing the version key."""
    desk = _Desk(tmp_path)
    store_data = {"alerts": {"idea-1": GONE}}
    desk.store.write_text(json.dumps(store_data))
    return desk


def test_boolean_true_version_shows_both_alerts(tmp_path: Path) -> None:
    """Version true (boolean) is not plain integer 1 so both alerts show."""
    desk = _make_bad_store(tmp_path, True)
    assert desk.shown() == ["idea-1", "idea-2"]


def test_float_1_0_version_shows_both_alerts(tmp_path: Path) -> None:
    """Version 1.0 (float) is not plain integer 1 so both alerts show."""
    desk = _make_bad_store(tmp_path, 1.0)
    assert desk.shown() == ["idea-1", "idea-2"]


def test_string_1_version_shows_both_alerts(tmp_path: Path) -> None:
    """Version "1" (string) is not plain integer 1 so both alerts show."""
    desk = _make_bad_store(tmp_path, "1")
    assert desk.shown() == ["idea-1", "idea-2"]


def test_missing_version_shows_both_alerts(tmp_path: Path) -> None:
    """A store without a version key is damaged so both alerts show."""
    desk = _make_missing_version_store(tmp_path)
    assert desk.shown() == ["idea-1", "idea-2"]


def test_wrong_number_version_shows_both_alerts(tmp_path: Path) -> None:
    """Version 2 is not 1 so both alerts show."""
    desk = _make_bad_store(tmp_path, 2)
    assert desk.shown() == ["idea-1", "idea-2"]


def test_boolean_true_version_repaired_by_ack(tmp_path: Path) -> None:
    """Acknowledging repairs the store so the id is hidden."""
    desk = _make_bad_store(tmp_path, True)
    desk.act("idea-2", "acknowledge")
    assert desk.shown() == ["idea-1"]


def test_float_1_0_version_repaired_by_ack(tmp_path: Path) -> None:
    """Acknowledging repairs the store so the id is hidden."""
    desk = _make_bad_store(tmp_path, 1.0)
    desk.act("idea-2", "acknowledge")
    assert desk.shown() == ["idea-1"]


def test_string_1_version_repaired_by_ack(tmp_path: Path) -> None:
    """Acknowledging repairs the store so the id is hidden."""
    desk = _make_bad_store(tmp_path, "1")
    desk.act("idea-2", "acknowledge")
    assert desk.shown() == ["idea-1"]


def test_missing_version_repaired_by_ack(tmp_path: Path) -> None:
    """Acknowledging repairs the store so the id is hidden."""
    desk = _make_missing_version_store(tmp_path)
    desk.act("idea-2", "acknowledge")
    assert desk.shown() == ["idea-1"]


def test_wrong_number_version_repaired_by_ack(tmp_path: Path) -> None:
    """Acknowledging repairs the store so the id is hidden."""
    desk = _make_bad_store(tmp_path, 2)
    desk.act("idea-2", "acknowledge")
    assert desk.shown() == ["idea-1"]


def test_plain_integer_1_hides_intended_alert(tmp_path: Path) -> None:
    """Version 1 as plain integer hides only the acknowledged id."""
    desk = _make_bad_store(tmp_path, 1)
    assert desk.shown() == ["idea-2"]


def test_plain_integer_1_store_is_valid(tmp_path: Path) -> None:
    """A store with plain integer 1 is kept and not repaired."""
    desk = _make_bad_store(tmp_path, 1)
    desk.act("idea-2", "acknowledge")
    store = json.loads(desk.store.read_text())
    assert store["version"] == 1
    assert "idea-1" in store["alerts"]
    assert "idea-2" in store["alerts"]
