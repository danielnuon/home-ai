---
id: at3-queue-alerts
kind: feature
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - src/control_center/backends/queue_alerts.py
  - tests/aiplatform/test_at3_queue_alerts.py
checks:
  - python -m pytest -q tests/aiplatform/test_at3_queue_alerts.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/queue_alerts.py tests/aiplatform/test_at3_queue_alerts.py
  - ruff format --check src/control_center/backends/queue_alerts.py tests/aiplatform/test_at3_queue_alerts.py
  - mypy --follow-imports=silent src/control_center/backends/queue_alerts.py
  - pydoclint src/control_center/backends/queue_alerts.py
---
# Brain: alerts from the queue

## Goal
Brain reads the queue's `attention` rows as Today's alerts and remembers which ones the Owner acknowledged or snoozed. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "src/control_center/backends/queue_alerts.py",
        r"""from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import NoReturn

from control_center.contract.today import Alert, AlertAction
""",
        r"""import contextlib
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
""",
    ),
    (
        "src/control_center/backends/queue_alerts.py",
        r'''def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


''',
        r'''_FIELDS = {"id", "title", "detail", "since", "page"}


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
    if not isinstance(raw, dict) or raw.get("version") != 1:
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


''',
    ),
    (
        "src/control_center/backends/queue_alerts.py",
        r"""    _ = raw
    _not_written("at3-queue-alerts")
""",
        r"""    rows = raw.get("attention") if isinstance(raw, dict) else None
    found: dict[str, Alert] = {}
    for row in rows if isinstance(rows, list) else []:
        alert = _alert(row)
        if alert is not None:
            found.setdefault(alert.id, alert)
    return sorted(found.values(), key=lambda alert: alert.raised_at)[:LIMIT]
""",
    ),
    (
        "src/control_center/backends/queue_alerts.py",
        r"""        self._clock = clock
""",
        r"""        self._clock = clock
        self._lock = threading.Lock()
""",
    ),
    (
        "src/control_center/backends/queue_alerts.py",
        r'''        alert is shown twice rather than lost.
        """
        _not_written("at3-queue-alerts")
''',
        r'''        alert is shown twice rather than lost.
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
''',
    ),
    (
        "src/control_center/backends/queue_alerts.py",
        r'''        """  # noqa: DOC502 the queue task writing the body raises it
        _ = alert_id, action
        _not_written("at3-queue-alerts")
''',
        r'''        """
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
''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_at3_queue_alerts.py with this text.
```python
"""Today's alerts come from the queue's export; what the Owner did is Brain's own (at3)."""

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any

import pytest

from control_center.backends import queue_alerts
from control_center.backends.errors import NotFoundError
from control_center.backends.queue_alerts import QueueAlerts, read_rows
from control_center.contract.today import AlertAction

NOON = dt.datetime(2026, 1, 5, 12, tzinfo=dt.UTC)


def row(alert_id: str = "idea-1", **changes: Any) -> dict[str, Any]:
    """A row the queue may write."""
    good = {
        "id": alert_id,
        "title": "Work stopped",
        "detail": "Two tries failed.",
        "since": "2026-01-05T09:00:00+00:00",
        "page": "jobs",
    }
    return good | changes


class Desk:
    """Alerts on made-up files, with a clock the test moves."""

    def __init__(self, folder: Path) -> None:
        """Use ``folder`` for both files."""
        self.export = folder / "queue.json"
        self.store = folder / "alerts.json"
        self.now = NOON
        self.report("idea-1", "idea-2")

    def report(self, *ids: str) -> None:
        """Have the queue report these ids and no others."""
        self.export.write_text(json.dumps({"attention": [row(name) for name in ids]}))

    def alerts(self) -> QueueAlerts:
        """A new object on the same files, as after a restart."""
        return QueueAlerts(self.export, self.store, lambda: self.now)

    def shown(self) -> list[str]:
        """The ids on Today."""
        return [alert.id for alert in self.alerts().alerts()]

    def act(self, alert_id: str, action: Any) -> Any:
        """Do one thing to one alert."""
        return self.alerts().act(alert_id, AlertAction(action=action))


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    """Two reported alerts and no store."""
    return Desk(tmp_path)


def test_a_good_row() -> None:
    """Every field arrives, and each page has its address."""
    raw = {"attention": [row(), row("b" * 80, page="updates", detail="", title="t" * 80)]}
    first, second = read_rows(raw)
    assert first.model_dump() == {
        "id": "idea-1",
        "title": "Work stopped",
        "detail": "Two tries failed.",
        "status": {"status": "attention", "label": "Needs a look"},
        "href": "/agents",
        "raised_at": NOON.replace(hour=9),
        "state": "open",
        "snoozed_until": None,
    }
    assert second.href == "/updates"


BAD_ROWS: list[Any] = [
    None,
    ["id"],
    {key: value for key, value in row().items() if key != "detail"},
    row(extra="x"),
    row(title=5),
    row(title=""),
    row(title="t" * 81),
    row(title="two\nlines"),
    row(detail="d" * 401),
    row(detail=None),
    row(detail="half \ud800 pair"),
    row(detail="half \udfff pair"),
    row(""),
    row("a/b"),
    row("Idea"),
    row("-a"),
    row("a" * 81),
    row("a\n"),
    row(page="https://x.example"),
    row(page=["jobs"]),
    row(since="yesterday"),
    row(since="2026-01-05T09:00:00"),
    row(since=5),
]


@pytest.mark.parametrize("bad", BAD_ROWS)
def test_a_bad_row_is_skipped(bad: Any) -> None:
    """The good row beside it is still shown."""
    assert [alert.id for alert in read_rows({"attention": [bad, row("good")]})] == ["good"]


@pytest.mark.parametrize("raw", [None, [], "x", {}, {"attention": None}, {"attention": {}}])
def test_no_rows(raw: object) -> None:
    """An export without the list has no alerts."""
    assert read_rows(raw) == []


def test_the_oldest_twenty_once_each() -> None:
    """Sorted by time, not by text, and a repeated id counts once."""
    rows = [row(f"n-{n}", since=f"2026-01-05T09:{n:02}:00+00:00") for n in range(25)]
    early = row("early", since="2026-01-05T10:00:00+05:00")
    found = read_rows({"attention": [*reversed(rows), early, row("n-3", title="Again")]})
    assert [alert.id for alert in found] == ["early", *(f"n-{n}" for n in range(19))]
    assert {alert.title for alert in found} == {"Work stopped"}


def test_acknowledge_and_reopen(desk: Desk) -> None:
    """Acknowledged stays away after a restart; reopening brings it back."""
    done = desk.act("idea-1", "acknowledge")
    assert (done.id, done.state, done.snoozed_until) == ("idea-1", "acknowledged", None)
    assert desk.shown() == ["idea-2"]
    assert json.loads(desk.store.read_text()) == {
        "version": 1,
        "alerts": {"idea-1": {"state": "acknowledged"}},
    }
    again = desk.act("idea-1", "reopen")
    assert (again.state, again.snoozed_until) == ("open", None)
    assert desk.shown() == ["idea-1", "idea-2"]


def test_snooze_ends_after_four_hours(desk: Desk) -> None:
    """Gone until exactly four hours later, then open."""
    asleep = desk.act("idea-1", "snooze")
    assert (asleep.state, asleep.snoozed_until) == ("snoozed", NOON + dt.timedelta(hours=4))
    desk.now = NOON + dt.timedelta(hours=4, seconds=-1)
    assert desk.shown() == ["idea-2"]
    desk.now = NOON + dt.timedelta(hours=4)
    assert desk.shown() == ["idea-1", "idea-2"]
    assert {alert.state for alert in desk.alerts().alerts()} == {"open"}


def test_an_alert_nobody_reports(desk: Desk) -> None:
    """Refused without writing anything."""
    with pytest.raises(NotFoundError, match=r"^That alert no longer exists\.$"):
        desk.act("idea-3", "acknowledge")
    assert not desk.store.exists()


def test_the_store_is_private_and_small(desk: Desk) -> None:
    """Mode 600, no temporary file left, and ids the queue dropped are forgotten."""
    desk.act("idea-1", "acknowledge")
    desk.report("idea-2")
    desk.act("idea-2", "snooze")
    assert list(json.loads(desk.store.read_text())["alerts"]) == ["idea-2"]
    assert desk.store.stat().st_mode & 0o777 == 0o600
    assert sorted(os.listdir(desk.store.parent)) == ["alerts.json", "queue.json"]


GONE = {"state": "acknowledged"}
BAD_STORES = [
    "{",
    "[" * 100_000,
    "[]",
    json.dumps({"version": 2, "alerts": {"idea-1": GONE}}),
    json.dumps({"version": 1, "alerts": [GONE]}),
    json.dumps({"version": 1, "alerts": {"idea-1": "acknowledged"}}),
    json.dumps({"version": 1, "alerts": {"idea-1": {"state": "open"}}}),
    json.dumps({"version": 1, "alerts": {"idea-1": GONE | {"until": "x"}}}),
    json.dumps({"version": 1, "alerts": {"idea-1": {"state": "snoozed"}}}),
    json.dumps({"version": 1, "alerts": {"idea-1": {"state": "snoozed", "until": 5}}}),
    json.dumps({"version": 1, "alerts": {"idea-1": {"state": "snoozed", "until": "9999-01-01"}}}),
]


@pytest.mark.parametrize("text", BAD_STORES)
def test_a_damaged_store_hides_nothing(desk: Desk, text: str) -> None:
    """Shown twice rather than lost, and the next action repairs the file."""
    desk.store.write_text(text)
    assert desk.shown() == ["idea-1", "idea-2"]
    desk.act("idea-2", "acknowledge")
    assert desk.shown() == ["idea-1"]


def test_a_linked_store(desk: Desk) -> None:
    """It isn't followed, and the file it names stays as it was."""
    other = desk.store.parent / "other"
    other.write_text(json.dumps({"version": 1, "alerts": {"idea-1": GONE}}))
    before = other.read_bytes()
    desk.store.symlink_to(other)
    assert desk.shown() == ["idea-1", "idea-2"]
    desk.act("idea-2", "acknowledge")
    assert not desk.store.is_symlink()
    assert other.read_bytes() == before


def test_a_store_that_cannot_be_written(desk: Desk) -> None:
    """A folder in its place: the alerts show, and a failed action leaves no file behind."""
    desk.store.mkdir()
    assert desk.shown() == ["idea-1", "idea-2"]
    with pytest.raises(OSError):
        desk.act("idea-1", "acknowledge")
    assert sorted(os.listdir(desk.store.parent)) == ["alerts.json", "queue.json"]


@pytest.mark.parametrize("damage", ["missing", "link", "text", "deep"])
def test_without_a_readable_export(desk: Desk, damage: str) -> None:
    """No alerts rather than an error."""
    kept = desk.export.rename(desk.export.with_name("kept"))
    if damage == "link":
        desk.export.symlink_to(kept)
    elif damage != "missing":
        desk.export.write_text("{" if damage == "text" else "[" * 100_000)
    assert desk.shown() == []


def test_two_actions_at_once_wait_for_each_other(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lock covers reading and writing, so neither action is lost."""
    alerts = desk.alerts()
    held: list[bool] = []
    real = queue_alerts.os.replace

    def replace(source: str, target: Path) -> None:
        held.append(alerts._lock.locked())
        real(source, target)

    monkeypatch.setattr(queue_alerts.os, "replace", replace)
    alerts.act("idea-1", AlertAction(action="acknowledge"))
    assert held == [True]
    assert not alerts._lock.locked()
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. 

## Done when
Every check above passes in /work. Then submit.
