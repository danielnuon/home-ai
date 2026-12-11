"""Split and rewritten tasks in the local queue: ``replaces`` and ``control/<id>.split``."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_split", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def drop(q: Any, task_id: str, extra: str = "") -> None:
    """Put a spec in the inbox and ingest it."""
    (q.root / "inbox" / f"{task_id}.md").write_text(
        f"---\nid: {task_id}\n{extra}---\n# {task_id}\n"
    )
    q.ingest()


def block(q: Any, task_id: str) -> None:
    """Run a task out of attempts."""
    task = q.load(task_id)
    task.update(state="blocked", attempts=2, note="prompt outgrew the CODE context")
    q.save(task, "blocked")


def test_replaces_supersedes_a_failed_task_and_links_it(tmp_path: Path) -> None:
    """A spec that replaces a blocked task marks it superseded, naming every replacement."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "p1")
    block(q, "p1")
    drop(q, "p1a", "replaces: [p1]\n")
    drop(q, "p1b", "replaces: p1\n")
    old = q.load("p1")
    assert old["state"] == "superseded"
    assert old["replaced_by"] == ["p1a", "p1b"]
    assert old["note"] == "split into p1a, p1b"
    assert "p1" not in (q.root / "STATUS.md").read_text().split("## All tasks")[0]


def test_running_or_merged_tasks_are_never_superseded(tmp_path: Path) -> None:
    """A running or done task keeps its state; an unknown one is ignored; all are logged."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    drop(q, "b")
    q.claim(q.load("a"))
    done = q.load("b")
    done["state"] = "done"
    q.save(done, "done")
    drop(q, "c", "replaces: [a, b, ghost, c]\n")
    assert q.load("a")["state"] == "running"
    assert q.load("b")["state"] == "done"
    assert q.load("c")["state"] == "pending"
    assert (q.root / "logs" / "supervisor.log").read_text().count("not superseding") == 4


def test_split_control_file_backfills_an_old_split(tmp_path: Path) -> None:
    """``control/<id>.split`` lists the replacements; unknown ids in it are dropped."""
    q = tq.Queue(tmp_path / "q")
    for task_id in ("fv1", "fv1a", "fv1b"):
        drop(q, task_id)
    cancelled = q.load("fv1")
    cancelled["state"] = "cancelled"
    q.save(cancelled, "cancel")
    (q.root / "control" / "fv1.split").write_text("fv1a, fv1b\nnope ../etc\n")
    q.apply_controls()
    assert q.load("fv1")["replaced_by"] == ["fv1a", "fv1b"]
    assert not list((q.root / "control").iterdir())


def test_empty_split_control_is_refused(tmp_path: Path) -> None:
    """A split naming no known task changes nothing."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "x")
    block(q, "x")
    (q.root / "control" / "x.split").write_text("")
    q.apply_controls()
    assert q.load("x")["state"] == "blocked"


def test_dependents_wait_for_the_replacements(tmp_path: Path) -> None:
    """A task on a superseded dependency waits for its replacements, then bases on one in review."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "fv1")
    drop(q, "fv2", "depends_on: [fv1]\n")
    block(q, "fv1")
    drop(q, "fv1a", "replaces: [fv1]\n")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(q.load("fv2"), by_id) == "waits for fv1a (pending)"
    task = q.load("fv1a")
    task.update(state="review", branch="local/fv1a")
    q.save(task, "review")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(q.load("fv2"), by_id) is None
    assert q.base_for(q.load("fv2")) == "refs/heads/local/fv1a"


def test_supersede_cycle_does_not_hang(tmp_path: Path) -> None:
    """Two tasks that name each other resolve without looping."""
    q = tq.Queue(tmp_path / "q")
    for task_id in ("a", "b", "c"):
        drop(q, task_id)
    for task_id, other in (("a", "b"), ("b", "a")):
        task = q.load(task_id)
        task.update(state="superseded", replaced_by=[other])
        q.save(task, "superseded")
    drop(q, "d", "depends_on: [a]\n")
    assert tq.resolved_deps(q.load("d"), {t["id"]: t for t in q.tasks()}) == []


def test_retry_clears_the_link(tmp_path: Path) -> None:
    """Retrying a superseded task puts it back in line without its old replacements."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    drop(q, "b", "replaces: [a]\n")
    (q.root / "control" / "a.retry").write_text("")
    q.apply_controls()
    assert q.load("a")["state"] == "pending"
    assert q.load("a")["replaced_by"] == []


def test_export_carries_the_link(tmp_path: Path) -> None:
    """Brain's copy names the replacements of a superseded task."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    drop(q, "b", "replaces: [a]\n")
    task = tq.export_task(q.load("a"), {t["id"]: t for t in q.tasks()}, q)
    assert task["state"] == "superseded"
    assert task["replaced_by"] == ["b"]
