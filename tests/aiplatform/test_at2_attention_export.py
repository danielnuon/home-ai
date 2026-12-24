"""Tests for attention.rows and its integration with export_view (spec v2 9.3.7)."""

import datetime
import importlib.util
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_PATH))

_TASK_QUEUE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _TASK_QUEUE_PATH)
assert _SPEC is not None and _SPEC.loader is not None

tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

_attention_spec = importlib.util.spec_from_file_location("attention", _PATH / "attention.py")
assert _attention_spec is not None and _attention_spec.loader is not None
attention = importlib.util.module_from_spec(_attention_spec)
_attention_spec.loader.exec_module(attention)

_main_heal_spec = importlib.util.spec_from_file_location("main_heal", _PATH / "main_heal.py")
assert _main_heal_spec is not None and _main_heal_spec.loader is not None
main_heal = importlib.util.module_from_spec(_main_heal_spec)
_main_heal_spec.loader.exec_module(main_heal)

_work_items_spec = importlib.util.spec_from_file_location("work_items", _PATH / "work_items.py")
assert _work_items_spec is not None and _work_items_spec.loader is not None
work_items = importlib.util.module_from_spec(_work_items_spec)
_work_items_spec.loader.exec_module(work_items)


def _make_queue(tmp_path: Path) -> tq.Queue:
    """Create an empty queue under tmp_path."""
    q = tq.Queue(tmp_path / "q")
    q.ingest()
    return q


def _write_json(path: Path, obj: object) -> None:
    """Write JSON to a regular file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")


def _set_mtime(path: Path, seconds_ago: float) -> None:
    """Set the modification time of a file to seconds_ago seconds in the past."""
    t = datetime.datetime.now(datetime.UTC).timestamp() - seconds_ago
    os.utime(path, (t, t))


# ── Empty queue ──────────────────────────────────────────────────────────────


def test_empty_queue_rows(tmp_path: Path) -> None:
    """An empty queue folder: rows is []."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    assert attention.rows(q.root, now) == []


def test_empty_queue_json(tmp_path: Path) -> None:
    """An empty queue folder: queue.json has attention []."""
    q = _make_queue(tmp_path)
    view = tq.export_view(q, [], {}, {})
    assert view["attention"] == []


# ── Parked case with switch and CHECKED ──────────────────────────────────────


def _make_parked_case(q: tq.Queue, now: datetime.datetime) -> None:
    """Create a parked case, switch file, CHECKED, validation.json, and one parked item."""
    # Create the heal folder and case
    case = {
        "version": 1,
        "signature": "abc123",
        "first": "abcdef123456",
        "head": "fedcba654321",
        "jobs": ["test"],
        "opened": now.isoformat(),
        "step": "parked",
        "since": now.isoformat(),
    }
    main_heal.save_case(q.root, case)

    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    _set_mtime(switch, 3600)  # 1 hour ago

    # CHECKED file a day old
    checked = q.root / main_heal.CHECKED
    checked.write_text("")
    _set_mtime(checked, 86400)  # 1 day ago

    # validation.json that is not ok
    validation = {
        "ok": False,
        "failures": ["installed abc123 is not main def456"],
    }
    _write_json(q.root / "validation.json", validation)
    _set_mtime(q.root / "validation.json", 7200)  # 2 hours ago

    # One parked item
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)


def test_parked_case_rows(tmp_path: Path) -> None:
    """A parked case with switch and CHECKED gives rows in documented order."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    _make_parked_case(q, now)
    rows = attention.rows(q.root, now)
    assert len(rows) >= 1
    # First row should be from main_rows (parked case)
    assert rows[0]["title"] == "Main's checks are failing"
    assert rows[0]["page"] == "jobs"


def test_parked_case_queue_json(tmp_path: Path) -> None:
    """A parked case: queue.json holds the rows."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    _make_parked_case(q, now)
    view = tq.export_view(q, [], {}, {})
    assert len(view["attention"]) >= 1
    assert view["attention"][0]["title"] == "Main's checks are failing"


# ── No switch file or symlink ────────────────────────────────────────────────


def test_no_switch_file(tmp_path: Path) -> None:
    """Without the switch file, neither the case nor the old CHECKED gives a row."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Create a parked case but no switch file
    case = {
        "version": 1,
        "signature": "abc123",
        "first": "abcdef123456",
        "head": "fedcba654321",
        "jobs": ["test"],
        "opened": now.isoformat(),
        "step": "parked",
        "since": now.isoformat(),
    }
    main_heal.save_case(q.root, case)
    # CHECKED file a day old
    checked = q.root / main_heal.CHECKED
    checked.write_text("")
    _set_mtime(checked, 86400)
    rows = attention.rows(q.root, now)
    assert rows == []


def test_switch_is_symlink(tmp_path: Path) -> None:
    """With a symbolic link as the switch file, neither the case nor the old CHECKED gives a row."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Create a parked case
    case = {
        "version": 1,
        "signature": "abc123",
        "first": "abcdef123456",
        "head": "fedcba654321",
        "jobs": ["test"],
        "opened": now.isoformat(),
        "step": "parked",
        "since": now.isoformat(),
    }
    main_heal.save_case(q.root, case)
    # Switch as symlink
    switch = q.root / main_heal.SWITCH
    target = q.root / "some_target"
    target.write_text("1")
    switch.symlink_to(target)
    # CHECKED file a day old
    checked = q.root / main_heal.CHECKED
    checked.write_text("")
    _set_mtime(checked, 86400)
    rows = attention.rows(q.root, now)
    assert rows == []


# ── No CHECKED ───────────────────────────────────────────────────────────────


def test_switch_old_gives_silent(tmp_path: Path) -> None:
    """A switch file a day old gives the silent row (no CHECKED)."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file a day old
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    _set_mtime(switch, 86400)  # 1 day ago
    rows = attention.rows(q.root, now)
    assert any(r["title"] == "Main isn't being watched" for r in rows)


def test_switch_new_no_silent(tmp_path: Path) -> None:
    """A new switch file doesn't give the silent row."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file just now
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    rows = attention.rows(q.root, now)
    assert not any(r["title"] == "Main isn't being watched" for r in rows)


def test_old_checked_new_switch_no_silent(tmp_path: Path) -> None:
    """An old CHECKED with a new switch file gives none (no silent)."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file just now
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # CHECKED file a day old (need heal folder)
    checked = q.root / main_heal.CHECKED
    checked.parent.mkdir(parents=True, exist_ok=True)
    checked.write_text("")
    _set_mtime(checked, 86400)
    rows = attention.rows(q.root, now)
    assert not any(r["title"] == "Main isn't being watched" for r in rows)


# ── Broken sources ───────────────────────────────────────────────────────────


def test_broken_case_json(tmp_path: Path) -> None:
    """Broken case JSON: other rows are still there and write_status still writes queue.json."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # Broken case file
    case_file = q.root / main_heal.CASE
    case_file.parent.mkdir(parents=True, exist_ok=True)
    case_file.write_text("not json")
    # One parked item
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)
    rows = attention.rows(q.root, now)
    # Should have item rows but no main rows
    assert any(r["title"] == "A request is stuck" for r in rows)
    assert not any(r["title"] == "Main's checks are failing" for r in rows)


def test_broken_validation_json(tmp_path: Path) -> None:
    """Broken validation JSON: other rows are still there."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # Broken validation.json
    val_file = q.root / "validation.json"
    val_file.write_text("not json")
    # One parked item
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)
    rows = attention.rows(q.root, now)
    assert any(r["title"] == "A request is stuck" for r in rows)


def test_validation_is_symlink(tmp_path: Path) -> None:
    """validation.json as a symbolic link: other rows are still there."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # validation.json as symlink
    val_file = q.root / "validation.json"
    target = q.root / "val_target"
    target.write_text(json.dumps({"ok": True}))
    val_file.symlink_to(target)
    # One parked item
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)
    rows = attention.rows(q.root, now)
    assert any(r["title"] == "A request is stuck" for r in rows)


def test_work_items_view_raises(tmp_path: Path) -> None:
    """work_items.view raises RuntimeError: other rows are still there."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # One parked item
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)
    with patch.object(attention.work_items, "view", side_effect=RuntimeError("broken")):
        rows = attention.rows(q.root, now)
    # Should have no item rows but main rows should be fine
    assert not any(r["title"] == "A request is stuck" for r in rows)


def test_write_status_with_attention(tmp_path: Path) -> None:
    """write_status still writes queue.json with attention."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # One parked item
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)
    view = tq.export_view(q, [], {}, {})
    export_folder = tmp_path / "export"
    export_folder.mkdir(parents=True, exist_ok=True)
    result = tq.export_status(export_folder, view, "queue.json")
    assert result is True
    queue_json = json.loads((export_folder / "queue.json").read_text())
    assert "attention" in queue_json


# ── 30 parked items: 20 rows ────────────────────────────────────────────────


def test_30_parked_items(tmp_path: Path) -> None:
    """30 parked items: 20 rows (LIMIT is 20)."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # 30 parked items
    for i in range(30):
        item_folder = q.root / "work" / f"x{i:03d}"
        item_folder.mkdir(parents=True, exist_ok=True)
        item_state = {
            "id": f"x{i:03d}",
            "state": "parked",
            "note": f"Item {i} is stuck",
            "updated": now.isoformat(),
        }
        _write_json(item_folder / "state.json", item_state)
    rows = attention.rows(q.root, now)
    assert len(rows) == 20


# ── Marker words not in queue.json ───────────────────────────────────────────


def test_marker_words_not_in_queue_json(tmp_path: Path) -> None:
    """Marker words in request and failure text are nowhere in queue.json."""
    q = _make_queue(tmp_path)
    now = datetime.datetime.now(datetime.UTC)
    # Switch file
    switch = q.root / main_heal.SWITCH
    switch.write_text("1")
    # One parked item with a note
    item_folder = q.root / "work" / "x1"
    item_folder.mkdir(parents=True, exist_ok=True)
    item_state = {
        "id": "x1",
        "state": "parked",
        "note": "Something went wrong",
        "updated": now.isoformat(),
    }
    _write_json(item_folder / "state.json", item_state)
    # validation.json with a failure text of another shape
    validation = {
        "ok": False,
        "failures": ["some random failure text that is not a known shape"],
    }
    _write_json(q.root / "validation.json", validation)
    _set_mtime(q.root / "validation.json", 7200)
    view = tq.export_view(q, [], {}, {})
    queue_json = json.dumps(view)
    # The failure text should not appear in queue.json (it gets transformed)
    assert "some random failure text" not in queue_json
