"""Split and rewritten tasks in the local queue: ``replaces`` and ``control/<id>.split``."""

import datetime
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
        f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# {task_id}\n"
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


def test_cycle_waits_instead_of_starting(tmp_path: Path) -> None:
    """Two tasks that name each other leave a dependent waiting, not eligible on main."""
    q = tq.Queue(tmp_path / "q")
    for task_id in ("a", "b"):
        drop(q, task_id)
    for task_id, other in (("a", "b"), ("b", "a")):
        task = q.load(task_id)
        task.update(state="superseded", replaced_by=[other])
        q.save(task, "superseded")
    drop(q, "d", "depends_on: [a]\n")
    by_id = {t["id"]: t for t in q.tasks()}
    assert tq.resolved_deps(q.load("d"), by_id) == ["a"]
    assert q.waiting_reason(q.load("d"), by_id) == "waits for a (superseded)"


def test_split_back_onto_the_replacement_is_refused(tmp_path: Path) -> None:
    """``b replaces a`` then ``a.split -> b``... and back: the loop is refused, a stays linked."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    drop(q, "b", "replaces: [a]\n")
    (q.root / "control" / "b.split").write_text("a")
    q.apply_controls()
    assert q.load("b")["state"] == "pending"
    assert q.load("a")["replaced_by"] == ["b"]


def test_replacement_that_depends_on_the_old_task_is_refused(tmp_path: Path) -> None:
    """A rewrite stacked on the old task's branch does not supersede it (it would wait forever)."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    drop(q, "b", "depends_on: [a]\nreplaces: [a]\n")
    assert q.load("a")["state"] == "pending"
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(q.load("b"), by_id) == "waits for a (pending)"


def test_two_deps_split_into_one_task(tmp_path: Path) -> None:
    """Two dependencies replaced by the same task resolve to it once."""
    q = tq.Queue(tmp_path / "q")
    for task_id in ("a", "b"):
        drop(q, task_id)
    drop(q, "d", "depends_on: [a, b]\n")
    drop(q, "x", "replaces: [a, b]\n")
    assert tq.resolved_deps(q.load("d"), {t["id"]: t for t in q.tasks()}) == ["x"]


def test_replacing_a_running_task_waits_for_the_run(tmp_path: Path) -> None:
    """A spec replacing a running task leaves a split request that applies once the run ends."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    q.claim(q.load("a"))
    drop(q, "b", "replaces: a\n")
    q.apply_controls()
    assert q.load("a")["state"] == "running"
    task = q.load("a")
    task["state"] = "blocked"
    q.save(task, "blocked")
    q.apply_controls()
    assert q.load("a")["replaced_by"] == ["b"]


def test_split_request_is_kept_until_the_specs_arrive(tmp_path: Path) -> None:
    """A split naming tasks not queued yet waits in the control folder."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    block(q, "a")
    (q.root / "control" / "a.split").write_text("a1, a2")
    q.apply_controls()
    assert (q.root / "control" / "a.split").exists()
    drop(q, "a1")
    q.apply_controls()
    assert q.load("a")["replaced_by"] == ["a1"]
    assert not (q.root / "control" / "a.split").exists()


def test_comma_list_without_brackets(tmp_path: Path) -> None:
    """``replaces: a, b`` names both tasks."""
    q = tq.Queue(tmp_path / "q")
    for task_id in ("a", "b"):
        drop(q, task_id)
    drop(q, "c", "replaces: a, b\n")
    assert q.load("a")["state"] == q.load("b")["state"] == "superseded"


def test_control_directory_is_skipped(tmp_path: Path) -> None:
    """A folder in the control folder is not a request and does not stop the queue."""
    q = tq.Queue(tmp_path / "q")
    drop(q, "a")
    (q.root / "control" / "a.split").mkdir()
    q.apply_controls()
    assert q.load("a")["state"] == "pending"


def test_hourly_activity_buckets_and_counts_review_once(tmp_path: Path) -> None:
    """Events land in their UTC hour; a merge after review is not counted again; junk is skipped."""
    events = tmp_path / "events.jsonl"
    lines = [
        "{cut line",
        '{"time": "2026-12-10T18:59:59+00:00", "id": "a", "event": "claimed"}',
        '{"time": "2026-12-10T19:00:00+00:00", "id": "a", "event": "review"}',
        '{"time": "2026-12-10T19:30:00+00:00", "id": "a", "event": "done"}',
        '{"time": "2026-12-10T19:40:00+00:00", "id": "b", "event": "failed"}',
        '{"time": "2026-12-09T10:00:00+00:00", "id": "c", "event": "review"}',
    ]
    events.write_text("\n".join(lines) + "\n")
    at = datetime.datetime(2026, 12, 10, 19, 45, tzinfo=datetime.UTC)
    hours = tq.hourly_activity(events, at)
    assert len(hours) == 24
    assert hours[-1] == {
        "hour": "2026-12-10T19:00:00+00:00",
        "started": 0,
        "finished": 1,
        "failed": 1,
    }
    assert hours[-2]["started"] == 1
    assert sum(h["finished"] for h in hours) == 1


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
    task = tq.export_task(
        q.load("a"), {t["id"]: t for t in q.tasks()}, q, tq.hiding(q.root, q.tasks())
    )
    assert task["state"] == "superseded"
    assert task["replaced_by"] == ["b"]
