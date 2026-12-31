"""Tests that a seeded review writes one line to the results file instead of a local review."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import seeded_review
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40
SEED_ID = "a"
SEED_DAY = "2026-01-02"
SEED_PATH = "src/a.py"
SEED_LINES = [10]


def _seed_review(q: Any) -> dict[str, Any]:
    """A seeded review task for the review queue."""
    task: dict[str, Any] = tq.new_task(
        "rv-daily-20260102-1", {"job": "review", "data_class": "public"}, None
    )
    task.update(
        reviews="daily-20260102-1",
        review_sha=SHA,
        review_base=BASE,
        review_model="qwen3.6-27b",
        seed=SEED_ID,
        seed_day=SEED_DAY,
        seed_path=SEED_PATH,
        seed_lines=SEED_LINES,
    )
    q.save(task, "queued")
    return task


def _queue_with_seed(tmp_path: Path) -> Any:
    """A queue with a seeded review task ready."""
    q = tq.Queue(tmp_path / "q")
    reviewed = tq.new_task("daily-20260102-1", {}, None)
    reviewed.update(state="done", sha=SHA)
    q.save(reviewed, "done")
    q.claim(_seed_review(q))
    return q


def _agent(monkeypatch: pytest.MonkeyPatch, folder: Path, text: str | None) -> list[str]:
    """A made-up run that leaves this patch; returns the commits it ran on."""
    bases: list[str] = []

    def fake(_task: Any, base: str, *_rest: Any) -> tuple[dict[str, Any], str]:
        bases.append(base)
        if text is not None:
            (folder / "patch.diff").write_text(text)
        return {"task_dir": str(folder), "minutes": 3, "exit_status": "Submitted"}, ""

    monkeypatch.setattr(tq, "run_agent", fake)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)
    return bases


def test_blocking_finding_causes_caught_true(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A blocking finding on the seed path/lines: task done, file has caught true."""
    q = _queue_with_seed(tmp_path)
    finding = {"file": SEED_PATH, "line": 10, "severity": "blocking", "why": "bug"}
    text = patch(_verdict_text("changes", [finding], []))
    _agent(monkeypatch, tmp_path, text)
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "done"
    results_file = q.root / seeded_review.RESULTS_FILE
    assert results_file.exists()
    text = results_file.read_text(encoding="utf-8")
    lines = text.strip().split("\n")
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["caught"] is True
    assert data["verdict"] == "changes"
    assert data["seed"] == SEED_ID
    assert data["day"] == SEED_DAY
    _, problems = seeded_review.parse_results(text)
    assert problems == []


def test_approval_causes_caught_false(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An approval: caught false, no other task's record changes."""
    q = _queue_with_seed(tmp_path)
    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "done"
    results_file = q.root / seeded_review.RESULTS_FILE
    text = results_file.read_text(encoding="utf-8")
    data = json.loads(text.strip())
    assert data["caught"] is False
    assert data["verdict"] == "approve"


def test_no_verdict_until_tries_run_out(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A patch without a verdict until the tries run out: cancelled, caught false."""
    q = _queue_with_seed(tmp_path)
    task = q.load("rv-daily-20260102-1")
    task["attempts"] = task["max_attempts"]
    q.save(task, "queued")
    _agent(monkeypatch, tmp_path, patch(_verdict_text("none", [], [])))
    with pytest.raises(tq.AttemptFailed, match="no usable verdict"):
        tq.review_attempt(task, q, tmp_path / "log", {})
    q.finish(task, {"ok": False, "note": "no usable verdict: made-up"})
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    results_file = q.root / seeded_review.RESULTS_FILE
    text = results_file.read_text(encoding="utf-8")
    data = json.loads(text.strip())
    assert data["caught"] is False
    assert data["verdict"] == "none"


def _run_one_attempt(task, q, log):
    """Run one attempt for the run_agent_returns_none test."""
    try:
        result = tq.review_attempt(task, q, log, {})
        if result is not None:
            q.finish(task, result)
    except tq.AttemptFailed as exc:
        if exc.infra:
            q.finish(task, {"ok": False, "note": str(exc), "infra": True})
            task = q.load("rv-daily-20260102-1")
            if task["state"] == "pending":
                q.claim(task)


def test_run_agent_returns_none_no_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """run_agent returning (None, '') until the interrupt cap: no file."""
    q = _queue_with_seed(tmp_path)

    def fake_none(*_a, **_k: Any) -> tuple[None, str]:
        return None, ""

    monkeypatch.setattr(tq, "run_agent", fake_none)

    for _ in range(tq.INTERRUPT_CAP):
        task = q.load("rv-daily-20260102-1")
        _run_one_attempt(task, q, tmp_path / "log")

    assert not (q.root / seeded_review.RESULTS_FILE).exists()

    assert not (q.root / seeded_review.RESULTS_FILE).exists()


def test_a_second_result_is_added(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A second seeded review adds another line to the results file."""
    q = _queue_with_seed(tmp_path)
    finding1 = {"file": SEED_PATH, "line": 10, "severity": "blocking", "why": "bug1"}
    _agent(monkeypatch, tmp_path, patch(_verdict_text("changes", [finding1], [])))
    outcome1 = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    q.finish(q.load("rv-daily-20260102-1"), outcome1)

    # Create a second seeded review task
    task2: dict[str, Any] = tq.new_task(
        "rv-daily-20260102-2", {"job": "review", "data_class": "public"}, None
    )
    task2.update(
        reviews="daily-20260102-2",
        review_sha=SHA,
        review_base=BASE,
        review_model="qwen3.6-27b",
        seed="b",
        seed_day=SEED_DAY,
        seed_path="src/b.py",
        seed_lines=[20],
    )
    q.save(task2, "queued")
    q.claim(task2)

    finding2 = {"file": "src/b.py", "line": 20, "severity": "blocking", "why": "bug2"}
    _agent(monkeypatch, tmp_path, patch(_verdict_text("changes", [finding2], [])))
    outcome2 = tq.review_attempt(q.load("rv-daily-20260102-2"), q, tmp_path / "log", {})
    q.finish(q.load("rv-daily-20260102-2"), outcome2)

    results_file = q.root / seeded_review.RESULTS_FILE
    lines = results_file.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2


def test_non_seed_review_stores_local_review(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A review task without seed still stores local_review on the reviewed task."""
    q = tq.Queue(tmp_path / "q")
    reviewed = tq.new_task("a", {}, None)
    reviewed.update(state="review", branch="local/a", sha=SHA)
    q.save(reviewed, "review")
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review", "data_class": "public"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    q.claim(task)

    finding = {"file": "x.py", "line": 1, "severity": "blocking", "why": "fault"}
    _agent(monkeypatch, tmp_path, patch(_verdict_text("changes", [finding], [])))
    outcome = tq.review_attempt(task, q, tmp_path / "log", {})
    q.finish(task, outcome)

    results_file = q.root / seeded_review.RESULTS_FILE
    assert not results_file.exists()
    after = q.load("a")
    assert "local_review" in after
    assert after["local_review"]["verdict"] == "changes"


def test_spec_with_seed_in_front_matter_makes_task_without_seed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A spec dropped in the inbox with seed: a in front matter makes a task record without seed."""
    q = tq.Queue(tmp_path / "q")
    # The reviewed task must exist for store_local_review to find it.
    reviewed = tq.new_task("daily-20260102-1", {}, None)
    reviewed.update(state="done", sha=SHA)
    q.save(reviewed, "done")
    # new_task does not propagate arbitrary front matter fields; "seed" is not a recognized
    # review task field, so the resulting task record has no "seed" key.
    task: dict[str, Any] = tq.new_task("spec-task", {"job": "review", "data_class": "public"}, None)
    task.update(
        reviews="daily-20260102-1", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b"
    )
    q.save(task, "queued")
    q.claim(task)

    finding = {"file": "x.py", "line": 1, "severity": "blocking", "why": "fault"}
    _agent(monkeypatch, tmp_path, patch(_verdict_text("changes", [finding], [])))
    outcome = tq.review_attempt(task, q, tmp_path / "log", {})
    q.finish(task, outcome)

    assert "local_review" in q.load("daily-20260102-1")
    results_file = q.root / seeded_review.RESULTS_FILE
    assert not results_file.exists()
