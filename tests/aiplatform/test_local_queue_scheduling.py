"""Tests for the local task queue's scheduling (decision 230)."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def set_state(q: Any, task_id: str, state: str, **fields: Any) -> None:
    """Set a task's state and any other fields, and save it."""
    task = q.load(task_id)
    task.update(state=state, **fields)
    q.save(task, "test")


def test_eligible_orders_by_priority(tmp_path: Path) -> None:
    """eligible() orders by priority: a=30, b=10 gives [b, a]."""
    q = make(tmp_path, a="priority: 30\n", b="priority: 10\n")
    ids = [t["id"] for t in q.eligible()]
    assert ids == ["b", "a"]


def test_dependency_pending_not_eligible(tmp_path: Path) -> None:
    """A task whose dependency is pending is not eligible; after dep is review it is."""
    q = make(tmp_path, a="priority: 10\n", b="depends_on: [a]\npriority: 20\n")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("b"), by_id)
    assert "a" in reason
    set_state(q, "a", "review", branch="local/a")
    eligible = q.eligible()
    assert any(t["id"] == "b" for t in eligible)


def test_unknown_dependency(tmp_path: Path) -> None:
    """An unknown dependency gives a reason containing 'unknown dependency'."""
    q = make(tmp_path, a="depends_on: [nonexistent]\n")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("a"), by_id)
    assert "unknown dependency" in reason


def test_two_deps_in_review(tmp_path: Path) -> None:
    """Two dependencies both in review keep the task waiting; reason contains 'more than one'."""
    q = make(tmp_path, a="priority: 10\n", b="priority: 10\n", c="depends_on: [a, b]\n")
    set_state(q, "a", "review", branch="local/a")
    set_state(q, "b", "review", branch="local/b")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("c"), by_id)
    assert "more than one" in reason


def test_base_for_review_and_done(tmp_path: Path) -> None:
    """base_for gives refs/heads/local/a while a is in review, and origin/main once done."""
    q = make(tmp_path, a="priority: 10\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch="local/a")
    assert q.base_for(q.load("b")) == "refs/heads/local/a"
    set_state(q, "a", "done")
    assert q.base_for(q.load("b")) == "origin/main"


def test_finish_failure_then_blocked(tmp_path: Path) -> None:
    """After claim, finish ok=False attempt 1 sets pending; second sets blocked."""
    q = make(tmp_path, a="max_attempts: 2\n")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": False, "note": "agent ended LimitsExceeded"})
    task = q.load("a")
    assert task["state"] == "pending"
    assert task["attempts"] == 1
    q.claim(task)
    q.finish(task, {"ok": False, "note": "agent ended LimitsExceeded"})
    task = q.load("a")
    assert task["state"] == "blocked"
    assert task["note"] == "agent ended LimitsExceeded"


def test_finish_success_sets_review(tmp_path: Path) -> None:
    """Finish with ok=True sets review and branch."""
    q = make(tmp_path, a="")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": True, "branch": "local/a", "note": "3 checks passed"})
    task = q.load("a")
    assert task["state"] == "review"
    assert task["branch"] == "local/a"


def test_finish_infra_failure(tmp_path: Path) -> None:
    """Finish with infra=True leaves attempts==0, state pending, not_before later than now."""
    q = make(tmp_path, a="")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": False, "infra": True, "note": "docker down"})
    task = q.load("a")
    assert task["attempts"] == 0
    assert task["state"] == "pending"
    assert task["not_before"] is not None
    assert task["not_before"] > tq.now()
    assert q.eligible() == []


def fake_runner(fail: set[str], calls: list[tuple[str, str, int]]) -> Any:
    """A runner that records (id, base, attempt) and fails the ids in ``fail``."""

    def run(task: dict[str, Any], base: str, q: Any) -> dict[str, Any]:
        calls.append((task["id"], base, task["attempts"]))
        if task["id"] in fail:
            return {"ok": False, "note": "agent ended LimitsExceeded"}
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    return run


def test_recover_orphan_becomes_pending_then_blocked(tmp_path: Path) -> None:
    """recover(alive=lambda pid: False) turns running into pending, then blocked."""
    q = make(tmp_path, a="")
    set_state(q, "a", "running", pid=999999)
    q.recover(alive=lambda pid: False)
    task = q.load("a")
    assert task["state"] == "pending"
    assert task["interrupts"] == 1
    assert task["pid"] is None

    # Second recovery: set running again
    set_state(q, "a", "running", pid=999999)
    q.recover(alive=lambda pid: False)
    task = q.load("a")
    assert task["state"] == "pending"
    assert task["interrupts"] == 2

    # Third recovery: set running again
    set_state(q, "a", "running", pid=999999)
    q.recover(alive=lambda pid: False)
    task = q.load("a")
    assert task["state"] == "blocked"
    assert task["interrupts"] == 3


def test_recover_unchanged_for_non_running(tmp_path: Path) -> None:
    """Recover leaves pending, review and done tasks unchanged."""
    q = make(tmp_path, a="", b="", c="")
    set_state(q, "a", "pending")
    set_state(q, "b", "review")
    set_state(q, "c", "done")
    q.recover(alive=lambda pid: False)
    assert q.load("a")["state"] == "pending"
    assert q.load("b")["state"] == "review"
    assert q.load("c")["state"] == "done"


def test_supervise_dependency_order(tmp_path: Path) -> None:
    """Supervise runs a then b, recording correct base and ending in review."""
    q = make(tmp_path, a="", b="depends_on: [a]\n")
    calls: list[tuple[str, str, int]] = []
    tq.supervise(q, 2, fake_runner(set(), calls), idle_poll_s=0.01)
    assert calls == [("a", "origin/main", 1), ("b", "refs/heads/local/a", 1)]
    assert q.load("a")["state"] == "review"
    assert q.load("b")["state"] == "review"


def test_supervise_fail_then_success(tmp_path: Path) -> None:
    """C fails twice and ends blocked; d succeeds and ends review."""
    q = make(tmp_path, c="max_attempts: 2\n", d="")
    calls: list[tuple[str, str, int]] = []
    tq.supervise(q, 2, fake_runner({"c"}, calls), idle_poll_s=0.01)
    c_calls = [c for c in calls if c[0] == "c"]
    assert len(c_calls) == 2
    assert c_calls[0] == ("c", "origin/main", 1)
    assert c_calls[1] == ("c", "origin/main", 2)
    assert q.load("c")["state"] == "blocked"
    d_calls = [c for c in calls if c[0] == "d"]
    assert d_calls == [("d", "origin/main", 1)]
    assert q.load("d")["state"] == "review"


def test_supervise_empty_queue_returns(tmp_path: Path) -> None:
    """Supervise on an empty queue returns at once and writes status.json."""
    q = make(tmp_path)
    calls: list[tuple[str, str, int]] = []
    tq.supervise(q, 2, fake_runner(set(), calls), idle_poll_s=0.01)
    assert calls == []
    assert (q.root / "status.json").exists()


def test_final_failure_blocks_on_the_first_attempt(tmp_path: Path) -> None:
    """A failure marked final (the spec must change) blocks at once instead of retrying."""
    q = make(tmp_path, a="max_attempts: 3\n")
    task = q.load("a")
    q.claim(task)
    q.finish(task, {"ok": False, "final": True, "note": "prompt outgrew the CODE context"})
    task = q.load("a")
    assert task["state"] == "blocked"
    assert task["attempts"] == 3
    assert q.eligible() == []


def test_context_overflow_and_bad_front_matter_are_final(tmp_path: Path, monkeypatch: Any) -> None:
    """run.py's context stop and a YAML error end the task; other no-result runs stay infra."""
    q = make(tmp_path, a="")
    task = q.load("a")
    monkeypatch.setattr(tq, "sh", lambda *args, **kwargs: 0)
    cases = {
        "stopped: prompt reached the context target": (True, False),
        "mapping values are not allowed here": (True, False),
        "worker not reachable": (False, True),
    }
    for output, (final, infra) in cases.items():
        monkeypatch.setattr(tq, "run_agent", lambda *args, out=output: (None, out))
        outcome = tq.execute(task, "origin/main", q)
        assert outcome["ok"] is False
        assert outcome["final"] is final, output
        assert outcome["infra"] is infra, output


def test_named_gate_holds_until_its_file_exists(tmp_path: Path) -> None:
    """A task gated on a name waits until gates/<name> is written, then runs."""
    q = make(tmp_path, a="gates: [phase2-validated]\n")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(q.load("a"), by_id) == "gated on phase2-validated"
    assert q.eligible() == []
    (q.root / "gates" / "phase2-validated").write_text("")
    assert [t["id"] for t in q.eligible()] == ["a"]


def test_gate_symlink_does_not_open(tmp_path: Path) -> None:
    """A symlink in gates/ is not an open gate."""
    q = make(tmp_path, a="gates: [g]\n")
    target = tmp_path / "elsewhere"
    target.write_text("")
    (q.root / "gates" / "g").symlink_to(target)
    assert q.eligible() == []


def test_done_gate_waits_for_merge_not_review(tmp_path: Path) -> None:
    """done:<id> stays shut while the task is in review and opens once it is done."""
    q = make(tmp_path, a="priority: 10\n", b="gates: [done:a]\n")
    set_state(q, "a", "review", branch="local/a")
    assert "b" not in [t["id"] for t in q.eligible()]
    set_state(q, "a", "done")
    assert "b" in [t["id"] for t in q.eligible()]


def test_done_gate_on_unknown_task_stays_shut(tmp_path: Path) -> None:
    """done:<id> for a task the queue does not know never opens."""
    q = make(tmp_path, a="gates: [done:ghost]\n")
    assert q.eligible() == []


def test_malformed_gate_never_opens(tmp_path: Path) -> None:
    """A gate name outside GATE_RE (path parts) never opens, even if a matching file exists."""
    q = make(tmp_path, a="gates: [../inbox]\n")
    assert q.eligible() == []
    assert q.gate_open("../inbox", {}) is False
    assert q.gate_open("Upper", {}) is False


def test_every_gate_must_open(tmp_path: Path) -> None:
    """With two gates, one open file is not enough."""
    q = make(tmp_path, a="gates: [one, two]\n")
    (q.root / "gates" / "one").write_text("")
    by_id = {t["id"]: t for t in q.tasks()}
    assert q.waiting_reason(q.load("a"), by_id) == "gated on two"
    (q.root / "gates" / "two").write_text("")
    assert [t["id"] for t in q.eligible()] == ["a"]


def test_spec_without_gates_is_not_gated(tmp_path: Path) -> None:
    """A spec with no gates field (and an old task file without one) is ready."""
    q = make(tmp_path, a="")
    task = q.load("a")
    task.pop("gates", None)
    q.save(task, "test")
    assert [t["id"] for t in q.eligible()] == ["a"]
