"""Control/<id>.fix turns review findings into a fix task."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_fix", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def drop(q, task_id, extra=""):
    """Put a spec in the inbox and ingest it."""
    (q.root / "inbox" / f"{task_id}.md").write_text(
        f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# {task_id}\n"
    )
    q.ingest()


def _make_task_spec(task_id, allowed_paths=None, checks=None):
    """Build a task spec string with optional front-matter fields."""
    lines = [
        "---",
        f"id: {task_id}",
        "data_class: public",
    ]
    if allowed_paths is not None:
        lines.append(f"allowed_paths: [{allowed_paths}]")
    if checks is not None:
        lines.append(f"checks: [{checks}]")
    lines.append("---")
    lines.append(f"# {task_id}")
    lines.append("")
    lines.append("## Goal")
    lines.append("A test task.")
    return "\n".join(lines) + "\n"


def _read_events(q):
    """Return list of event dicts from events.jsonl."""
    events_path = q.root / "events.jsonl"
    if not events_path.exists():
        return []
    import json

    return [json.loads(line) for line in events_path.read_text().splitlines()]


def _load_task_json(q, task_id):
    """Load a task's JSON state."""
    import json

    path = q.root / "tasks" / f"{task_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def test_fix_control_queues_fix_task(tmp_path: Path) -> None:
    """Writing control/<id>.fix with two findings queues <id>-f1."""
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    # Set state to review
    task = q.load(task_id)
    task["state"] = "review"
    q.save(task, "review")

    # Write findings
    findings = "Finding 1: something is wrong\nFinding 2: another issue\n"
    (q.root / "control" / f"{task_id}.fix").write_text(findings)

    q.apply_controls()
    q.ingest()

    # New task exists
    new_id = f"{task_id[:58]}-f1"
    new_task = _load_task_json(q, new_id)
    assert new_task is not None
    assert new_task["state"] == "pending"
    assert new_task["depends_on"] == [task_id]

    # Spec contains both findings
    spec_path = q.root / "tasks" / f"{new_id}.md"
    spec_text = spec_path.read_text()
    assert "Finding 1" in spec_text
    assert "Finding 2" in spec_text

    # Original stays review
    orig = _load_task_json(q, task_id)
    assert orig["state"] == "review"

    # Last event for the original task is fix_requested
    events = _read_events(q)
    orig_events = [e for e in events if e["id"] == task_id]
    assert orig_events[-1]["event"] == "fix_requested"
    assert "fix queued as" in orig_events[-1]["note"]
    # Original task replaced_by stays empty
    assert orig["replaced_by"] == []

    # Control file is gone
    assert not (q.root / "control" / f"{task_id}.fix").exists()


def test_second_fix_gives_f2(tmp_path: Path) -> None:
    """A second .fix after the first gives <id>-f2."""
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    task = q.load(task_id)
    task["state"] = "review"
    q.save(task, "review")

    # First fix
    (q.root / "control" / f"{task_id}.fix").write_text("Finding A\n")
    q.apply_controls()
    q.ingest()

    # Second fix
    (q.root / "control" / f"{task_id}.fix").write_text("Finding B\n")
    q.apply_controls()
    q.ingest()

    new_id2 = f"{task_id[:58]}-f2"
    new_task2 = _load_task_json(q, new_id2)
    assert new_task2 is not None
    assert new_task2["state"] == "pending"
    assert new_task2["depends_on"] == [task_id]


def test_fix_pending_task_creates_nothing(tmp_path: Path) -> None:
    """A .fix for a pending task creates no new task, removes control file."""
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    task = q.load(task_id)
    task["state"] = "pending"
    q.save(task, "pending")

    (q.root / "control" / f"{task_id}.fix").write_text("Finding X\n")
    q.apply_controls()

    # No new task
    new_id = f"{task_id[:58]}-f1"
    assert not (q.root / "tasks" / f"{new_id}.json").exists()

    # Control file removed
    assert not (q.root / "control" / f"{task_id}.fix").exists()

    # Task state unchanged
    orig = _load_task_json(q, task_id)
    assert orig["state"] == "pending"


def test_fix_blank_lines_creates_nothing(tmp_path: Path) -> None:
    """A .fix with only blank lines creates no new task."""
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    task = q.load(task_id)
    task["state"] = "review"
    q.save(task, "review")

    (q.root / "control" / f"{task_id}.fix").write_text("\n\n\n")
    q.apply_controls()

    new_id = f"{task_id[:58]}-f1"
    assert not (q.root / "tasks" / f"{new_id}.json").exists()

    # Control file removed
    assert not (q.root / "control" / f"{task_id}.fix").exists()

    # Task state unchanged
    orig = _load_task_json(q, task_id)
    assert orig["state"] == "review"


def test_fix_running_task_stays_in_control(tmp_path: Path) -> None:
    """A .fix for a running task stays in control/ and creates nothing."""
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    task = q.load(task_id)
    task["state"] = "running"
    q.save(task, "running")

    (q.root / "control" / f"{task_id}.fix").write_text("Finding X\n")
    q.apply_controls()

    # Control file still exists (running tasks are skipped)
    assert (q.root / "control" / f"{task_id}.fix").exists()

    # No new task
    new_id = f"{task_id[:58]}-f1"
    assert not (q.root / "tasks" / f"{new_id}.json").exists()


def test_fix_in_verbs() -> None:
    """Fix in tq.VERBS."""
    assert "fix" in tq.VERBS


def test_original_goal_no_front_matter(tmp_path: Path) -> None:
    """The fix spec's ## Original goal holds the original's Goal text.

    Nothing of its front matter appears under that heading.
    """
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    spec = _make_task_spec(
        task_id, allowed_paths="scripts/foo.py", checks="ruff check scripts/foo.py"
    )
    (q.root / "inbox" / f"{task_id}.md").write_text(spec)
    q.ingest()

    task = q.load(task_id)
    task["state"] = "review"
    q.save(task, "review")

    (q.root / "control" / f"{task_id}.fix").write_text("Finding X\n")
    q.apply_controls()
    q.ingest()

    new_id = f"{task_id[:58]}-f1"
    spec_path = q.root / "tasks" / f"{new_id}.md"
    spec_text = spec_path.read_text()

    # Original goal should contain the Goal text
    assert "## Original goal" in spec_text
    assert "A test task." in spec_text
    # But should NOT contain front matter under ## Original goal
    # (allowed_paths in front matter is fine, just not under Original goal)
    goal_section = spec_text.split("## Original goal\n")[1].split("\n\n")[0]
    assert "allowed_paths:" not in goal_section


def test_refusal_logs_pending(tmp_path: Path) -> None:
    """The refusal for a pending task logs a line containing refused fix for <id>: state pending."""
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    task = q.load(task_id)
    task["state"] = "pending"
    q.save(task, "pending")

    (q.root / "control" / f"{task_id}.fix").write_text("Finding X\n")
    q.apply_controls()

    # Check the log file
    log_path = q.root / "logs" / "supervisor.log"
    assert log_path.exists()
    log_text = log_path.read_text()
    assert f"refused fix for {task_id}: state pending" in log_text


def test_fix_file_longer_than_8000(tmp_path: Path) -> None:
    """A .fix file longer than 8000 characters.

    Only findings within the first 8000 characters reach the spec.
    """
    q = tq.Queue(tmp_path / "q")
    task_id = "task-abc123"
    drop(q, task_id, "allowed_paths: [scripts/foo.py]\nchecks: [ruff check scripts/foo.py]")

    task = q.load(task_id)
    task["state"] = "review"
    q.save(task, "review")

    # Create a findings string longer than 8000 chars
    # Put a unique finding after character 8000
    findings_before = "Finding before 8000\n"
    padding = "x" * (8000 - len(findings_before))
    unique_finding = "UNIQUE_FINDING_AFTER_8000"
    findings = findings_before + padding + unique_finding

    (q.root / "control" / f"{task_id}.fix").write_text(findings)
    q.apply_controls()
    q.ingest()

    new_id = f"{task_id[:58]}-f1"
    spec_path = q.root / "tasks" / f"{new_id}.md"
    spec_text = spec_path.read_text()

    # The finding before 8000 should be present
    assert "Finding before 8000" in spec_text
    # The unique finding after 8000 should NOT be present
    assert unique_finding not in spec_text
