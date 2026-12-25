---
id: at2t-export-tests
kind: test
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
depends_on: [at2-attention-export]
allowed_paths:
  - tests/aiplatform/test_at2_attention_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_at2_attention_export.py
  - ruff check tests/aiplatform/test_at2_attention_export.py
  - ruff format --check tests/aiplatform/test_at2_attention_export.py
---
# Tell the Owner: stronger tests of the export

## Goal
The review of at2 found its code right and its tests weak: the order, the times and most faults were not checked. The work below is finished and tested: apply it exactly and change nothing else.

## Step 1
Replace tests/aiplatform/test_at2_attention_export.py as a whole with this text.
```python
"""What the Owner should be told goes into the queue's export (at2)."""

import datetime
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import attention  # noqa: E402
import main_heal  # noqa: E402

_SPEC = importlib.util.spec_from_file_location("task_queue", LOCAL_CODER / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

NOW = datetime.datetime(2026, 1, 9, 12, tzinfo=datetime.UTC)
HOUR = datetime.timedelta(hours=1)
FIRST = "a" * 40
MARKER = "made-up-marker"
MAIN, SILENT = "Main's checks are failing", "Main isn't being watched"
INSTALL, ITEM = "The installed release needs a look", "A request is stuck"


def put(path: Path, text: str, ago: datetime.timedelta = HOUR) -> None:
    """Write a file whose time is ``ago`` before now."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    when = (NOW - ago).timestamp()
    os.utime(path, (when, when))


def park(root: Path, item: str) -> None:
    """A work item that is stuck."""
    state = {"state": "parked", "note": "No plan passed.", "updated": NOW.isoformat()}
    put(root / "work" / item / "state.json", json.dumps(state))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A queue folder in which every source has something to say."""
    root = tmp_path / "q"
    root.mkdir()
    put(root / main_heal.SWITCH, "", 30 * HOUR)
    case = {"version": 1, "signature": "", "first": FIRST, "head": FIRST, "jobs": ["test"]}
    since = {"opened": NOW.isoformat(), "since": NOW.isoformat()}
    main_heal.save_case(root, case | since | {"step": "parked"})
    put(root / main_heal.CHECKED, "", 24 * HOUR)
    failure = {"ok": False, "failures": ["installed commit unknown"]}
    put(root / "validation.json", json.dumps(failure), 2 * HOUR)
    park(root, "x1")
    return root


def titles(root: Path) -> list[str]:
    """The titles of the rows."""
    return [row["title"] for row in attention.rows(root, NOW)]


def test_an_empty_queue_says_nothing(tmp_path: Path) -> None:
    """No file, no row."""
    assert attention.rows(tmp_path, NOW) == []


def test_every_source_in_order(root: Path) -> None:
    """Main, its silence, the install and the item, each with its own time."""
    rows = attention.rows(root, NOW)
    assert [row["title"] for row in rows] == [MAIN, SILENT, INSTALL, ITEM]
    assert rows[1]["since"] == "2026-01-08T12:00:00+00:00"
    assert rows[2]["since"] == "2026-01-09T10:00:00+00:00"
    assert rows[2]["detail"] == "Installed commit unknown."
    note = hashlib.sha256(b"No plan passed.").hexdigest()[:8]
    assert (rows[3]["id"], rows[3]["detail"]) == (f"item-x1-{note}", "x1: No plan passed.")


@pytest.mark.parametrize("link", [False, True])
def test_switched_off_main_is_not_mentioned(root: Path, tmp_path: Path, link: bool) -> None:
    """No switch, or a link in its place: the case and the last look are old news."""
    (root / main_heal.SWITCH).unlink()
    if link:
        put(tmp_path / "real", "", 30 * HOUR)
        (root / main_heal.SWITCH).symlink_to(tmp_path / "real")
    assert titles(root) == [INSTALL, ITEM]


@pytest.mark.parametrize(
    ("switch", "checked", "silent"),
    [
        (30, None, True),
        (1, None, False),
        (1, 24, False),
        (30, 1, False),
        (24, 30, True),
    ],
)
def test_the_newer_time_counts(root: Path, switch: int, checked: int | None, silent: bool) -> None:
    """Six hours without a look, counted from the switch when that is later."""
    put(root / main_heal.SWITCH, "", switch * HOUR)
    if checked is None:
        (root / main_heal.CHECKED).unlink()
    else:
        put(root / main_heal.CHECKED, "", checked * HOUR)
    assert (SILENT in titles(root)) is silent


def test_a_linked_look_counts_as_none(root: Path, tmp_path: Path) -> None:
    """The time of a file elsewhere says nothing about main."""
    put(tmp_path / "new", "", HOUR)
    (root / main_heal.CHECKED).unlink()
    (root / main_heal.CHECKED).symlink_to(tmp_path / "new")
    assert SILENT in titles(root)


def test_a_broken_case_stops_nothing_else(root: Path) -> None:
    """A case that can't be read gives no row about a failure."""
    put(root / main_heal.CASE, "{")
    assert [title for title in titles(root) if title != SILENT] == [INSTALL, ITEM]


@pytest.mark.parametrize("text", ["{", "[]", "null", '{"ok": true}'])
def test_a_check_with_nothing_to_say(root: Path, text: str) -> None:
    """Broken, of another kind, or passed."""
    put(root / "validation.json", text)
    assert titles(root) == [MAIN, SILENT, ITEM]


def test_a_linked_check_is_not_read(root: Path, tmp_path: Path) -> None:
    """Its target could be any file."""
    (root / "validation.json").rename(tmp_path / "real.json")
    (root / "validation.json").symlink_to(tmp_path / "real.json")
    assert titles(root) == [MAIN, SILENT, ITEM]


@pytest.mark.parametrize(
    ("module", "name", "left"),
    [
        (attention.main_heal, "read_case", [INSTALL, ITEM]),
        (attention.work_items, "read_file", [MAIN, SILENT]),
        (attention.work_items, "view", [MAIN, SILENT, INSTALL]),
    ],
)
def test_a_source_that_raises(
    root: Path, monkeypatch: pytest.MonkeyPatch, module: Any, name: str, left: list[str]
) -> None:
    """The others go on. An item is read with ``read_file`` too, so it goes missing with it."""

    def broken(*_arguments: object) -> None:
        """Fail in a way nobody planned for."""
        raise RuntimeError(MARKER)

    monkeypatch.setattr(module, name, broken)
    assert titles(root) == left


def test_at_most_twenty(root: Path) -> None:
    """Main comes first, so it is never the one left out."""
    for number in range(30):
        park(root, f"y{number:02d}")
    found = titles(root)
    assert found[:3] == [MAIN, SILENT, INSTALL]
    assert len(found) == attention.LIMIT


def test_the_export_holds_the_rows(root: Path, tmp_path: Path) -> None:
    """``queue.json`` has them, and no text that isn't meant for Brain."""
    put(root / "work" / "x1" / "request.md", MARKER)
    failure = {"ok": False, "failures": [f"{MARKER} in another shape"]}
    put(root / "validation.json", json.dumps(failure))
    export = tmp_path / "export"
    export.mkdir()
    tq.Queue(root, export).write_status()
    text = (export / "queue.json").read_text(encoding="utf-8")
    shown = [row["title"] for row in json.loads(text)["attention"]]
    assert shown == [MAIN, SILENT, INSTALL, ITEM]
    assert MARKER not in text


def test_a_broken_source_never_stops_the_export(root: Path, tmp_path: Path) -> None:
    """The queue still writes its file."""
    put(root / main_heal.CASE, "{")
    put(root / "validation.json", "{")
    export = tmp_path / "export"
    export.mkdir()
    tq.Queue(root, export).write_status()
    view = json.loads((export / "queue.json").read_text(encoding="utf-8"))
    assert [row["title"] for row in view["attention"]] == [SILENT, ITEM]
```

## Step 2
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. 

## Done when
Every check above passes in /work. Then submit.
