"""Tests for the local task queue (decision 230)."""

import importlib.util
import json
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None


tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def spec(task_id: str, extra: str = "", title: str = "A task") -> str:
    """A minimal task spec with front matter."""
    return f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# {title}\n\nBody.\n"


def _old_spec(task_id: str, extra: str = "", title: str = "A task") -> str:
    """A minimal task spec with front matter."""
    return f"---\nid: {task_id}\n{extra}---\n# {title}\n\nBody.\n"


def queue_with(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with these inbox specs (file stem -> text), ingested."""
    q = tq.Queue(tmp_path / "q")
    for stem, text in specs.items():
        (q.root / "inbox" / f"{stem}.md").write_text(text)
    q.ingest()
    return q


# ── Intake ──────────────────────────────────────────────────────────────────


def test_one_spec_ingested(tmp_path: Path) -> None:
    """One spec is ingested: inbox gone, task file holds text, state pending."""
    q = queue_with(tmp_path, a=spec("a"))
    assert not (q.root / "inbox" / "a.md").exists()
    assert (q.root / "tasks" / "a.md").read_text() == spec("a")
    t = q.load("a")
    assert t["state"] == "pending"
    assert t["attempts"] == 0
    assert t["priority"] == 50
    assert t["max_attempts"] == 2
    assert t["depends_on"] == []
    assert t["title"] == "A task"


def test_front_matter_fields(tmp_path: Path) -> None:
    """Front matter fields are read: priority, max_attempts, depends_on."""
    q = queue_with(
        tmp_path,
        b=spec("b", "priority: 5\nmax_attempts: 3\ndepends_on: [a]\n"),
    )
    t = q.load("b")
    assert t["priority"] == 5
    assert t["max_attempts"] == 3
    assert t["depends_on"] == ["a"]


def test_single_string_depends_on(tmp_path: Path) -> None:
    """A single string depends_on also gives a list."""
    q = queue_with(tmp_path, c=spec("c", "depends_on: a\n"))
    t = q.load("c")
    assert t["depends_on"] == ["a"]


def test_bad_id_refused(tmp_path: Path) -> None:
    """A bad id is refused: no task made, inbox renamed to .refused."""
    q = tq.Queue(tmp_path / "q")
    (q.root / "inbox" / "x.md").write_text("---\nid: Bad Id\n---\n# T\n")
    q.ingest()
    assert not (q.root / "tasks" / "x.json").exists()
    assert (q.root / "inbox" / "x.refused").exists()


def test_no_front_matter_uses_stem(tmp_path: Path) -> None:
    """A spec with no front matter uses the file stem as its id."""
    q = tq.Queue(tmp_path / "q")
    (q.root / "inbox" / "mystem.md").write_text("# My title\n\nBody.\n")
    q.ingest()
    t = q.load("mystem")
    assert t["id"] == "mystem"


def test_reingest_blocked_replaces(tmp_path: Path) -> None:
    """Re-ingesting a spec for a blocked id replaces it."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.load("a")
    t["state"] = "blocked"
    t["attempts"] = 2
    t["created"] = created = "2026-01-01T00:00:00+00:00"
    q.save(t, "test")
    (q.root / "inbox" / "a.md").write_text(spec("a"))
    q.ingest()
    t2 = q.load("a")
    assert t2["state"] == "pending"
    assert t2["attempts"] == 0
    assert t2["created"] == created


def test_reingest_running_keeps_inbox(tmp_path: Path) -> None:
    """A spec for a running id stays in the inbox and the task is unchanged."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.load("a")
    t["state"] = "running"
    q.save(t, "test")
    (q.root / "inbox" / "a.md").write_text(spec("a"))
    q.ingest()
    assert (q.root / "inbox" / "a.md").exists()
    t2 = q.load("a")
    assert t2["state"] == "running"


# ── Controls and status ─────────────────────────────────────────────────────


def test_control_verbs(tmp_path: Path) -> None:
    """done, block and cancel set the states done, blocked and cancelled."""
    q = queue_with(tmp_path, a=spec("a"))
    for verb, expected_state in [("done", "done"), ("block", "blocked"), ("cancel", "cancelled")]:
        (q.root / "control" / f"a.{verb}").touch()
        q.apply_controls()
        t = q.load("a")
        assert t["state"] == expected_state
        assert not (q.root / "control" / f"a.{verb}").exists()


def test_retry_on_blocked(tmp_path: Path) -> None:
    """Retry on a blocked task with attempts 2 sets pending and attempts 0."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.load("a")
    t["state"] = "blocked"
    t["attempts"] = 2
    q.save(t, "test")
    (q.root / "control" / "a.retry").touch()
    q.apply_controls()
    t2 = q.load("a")
    assert t2["state"] == "pending"
    assert t2["attempts"] == 0


def test_unknown_id_control(tmp_path: Path) -> None:
    """A control file for an unknown id is removed and changes nothing."""
    q = queue_with(tmp_path, a=spec("a"))
    (q.root / "control" / "z.done").touch()
    q.apply_controls()
    assert not (q.root / "control" / "z.done").exists()
    assert [t["state"] for t in q.tasks()] == ["pending"]


def test_unknown_verb_control(tmp_path: Path) -> None:
    """An unknown verb control file is removed and changes nothing."""
    q = queue_with(tmp_path, a=spec("a"))
    (q.root / "control" / "a.explode").touch()
    q.apply_controls()
    assert not (q.root / "control" / "a.explode").exists()
    assert q.load("a")["state"] == "pending"


def test_control_running_kept(tmp_path: Path) -> None:
    """A control file for a running task is kept until it is no longer running."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.load("a")
    t["state"] = "running"
    q.save(t, "test")
    (q.root / "control" / "a.done").touch()
    q.apply_controls()
    assert (q.root / "control" / "a.done").exists()


def test_status_json_counts(tmp_path: Path) -> None:
    """status.json after two ingested tasks has counts == {"pending": 2}."""
    q = queue_with(tmp_path, a=spec("a"), b=spec("b"))
    status = json.loads((q.root / "status.json").read_text())
    assert status["counts"] == {"pending": 2}


def test_status_md_nothing(tmp_path: Path) -> None:
    """STATUS.md contains '## Needs Claude' and '- nothing'."""
    q = queue_with(tmp_path, a=spec("a"), b=spec("b"))
    md = (q.root / "STATUS.md").read_text()
    assert "## Needs Claude" in md
    assert "- nothing" in md


def test_status_md_blocked_note(tmp_path: Path) -> None:
    """After one task is blocked with a note, STATUS.md contains that note."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.load("a")
    t["state"] = "blocked"
    t["note"] = "agent ended LimitsExceeded"
    q.save(t, "blocked", t["note"])
    md = (q.root / "STATUS.md").read_text()
    assert "agent ended LimitsExceeded" in md


def test_events_jsonl_appends(tmp_path: Path) -> None:
    """Each save appends one line to events.jsonl with the task id and event."""
    q = queue_with(tmp_path, a=spec("a"))
    t = q.load("a")
    t["state"] = "blocked"
    q.save(t, "blocked", "test note")
    lines = (q.root / "events.jsonl").read_text().strip().split("\n")
    assert len(lines) == 2
    last = json.loads(lines[-1])
    assert last["id"] == "a"
    assert last["event"] == "blocked"


# ── Front matter (added in review) ──────────────────────────────────────────


def test_front_matter_subset() -> None:
    """Scalars, comments, quotes, inline and block lists parse as yaml.safe_load would."""
    text = (
        "---\nid: t1\nkind: tests        # tests | docs\npriority: 7\n"
        "depends_on: [a, 'b']\nallowed_paths:\n  - tests/x.py\n"
        'checks:\n  - python -m pytest -q tests/x.py\n  - "ruff check: x"\n---\n# T\n'
    )
    assert tq.parse_front(text) == {
        "id": "t1",
        "kind": "tests",
        "priority": "7",
        "depends_on": ["a", "b"],
        "allowed_paths": ["tests/x.py"],
        "checks": ["python -m pytest -q tests/x.py", "ruff check: x"],
    }


def test_front_matter_absent() -> None:
    """Text without a front matter block gives an empty mapping."""
    assert tq.parse_front("# Title\n\nid: not front matter\n") == {}
