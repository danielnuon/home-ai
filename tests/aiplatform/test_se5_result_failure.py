"""Tests that an unsafe seeded-review results path causes a clean cancellation."""

import os
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40


def _queue_with_seed(tmp_path: Path) -> Any:
    """A queue with a seeded review task ready."""
    q = tq.Queue(tmp_path / "q")
    reviewed = tq.new_task("daily-20260102-1", {}, None)
    reviewed.update(state="done", sha=SHA)
    q.save(reviewed, "done")
    task: dict[str, Any] = tq.new_task(
        "rv-daily-20260102-1", {"job": "review", "data_class": "public"}, None
    )
    task.update(
        reviews="daily-20260102-1",
        review_sha=SHA,
        review_base=BASE,
        review_model="qwen3.6-27b",
        seed="a",
        seed_day="2026-01-02",
        seed_path="src/a.py",
        seed_lines=[10],
    )
    q.save(task, "queued")
    q.claim(task)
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


def test_results_path_is_directory_causes_cancel(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A directory at the results path: task cancelled with generic note."""
    q = _queue_with_seed(tmp_path)
    results_path = q.root / "seeded-reviews.jsonl"
    results_path.parent.mkdir(exist_ok=True)
    results_path.mkdir(exist_ok=True)

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert review["note"]


def test_results_path_is_symlink_causes_cancel(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A symlink at the results path pointing to a sibling file: task cancelled."""
    q = _queue_with_seed(tmp_path)
    sentinel_file = tmp_path / "sibling.txt"
    sentinel_file.write_text("sentinel")
    results_path = q.root / "seeded-reviews.jsonl"
    results_path.parent.mkdir(exist_ok=True)
    results_path.symlink_to(sentinel_file)

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert review["note"]
    assert sentinel_file.read_text() == "sentinel"


def test_results_path_has_extra_hard_link_causes_cancel(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An extra hard link to the results file: task cancelled."""
    q = _queue_with_seed(tmp_path)
    sentinel_file = tmp_path / "hardlink_target.txt"
    sentinel_file.write_text("sentinel")
    results_path = q.root / "seeded-reviews.jsonl"
    results_path.parent.mkdir(exist_ok=True)
    os.link(str(sentinel_file), str(results_path))

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert review["note"]
    assert sentinel_file.read_text() == "sentinel"


def test_o_error_marker_is_contained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A mock OSError during _store_seed_result: marker absent from note and log."""
    q = _queue_with_seed(tmp_path)
    marker = "HARMLESS_MARKER_xyz"

    def fake_store(self: Any, task: Any, record: Any) -> None:
        raise OSError(marker)

    monkeypatch.setattr(tq.Queue, "_store_seed_result", fake_store)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert marker not in review.get("note", "")
    log_path = q.root / "logs" / "supervisor.log"
    if log_path.exists():
        assert marker not in log_path.read_text()


def test_no_regular_task_receives_verdict(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Only the seeded review is affected; no regular task gets a verdict."""
    q = _queue_with_seed(tmp_path)
    # Create a regular (non-seeded) task to ensure it is not affected.
    regular = tq.new_task("regular-task", {"job": "review", "data_class": "public"}, None)
    regular.update(
        reviews="daily-20260102-1",
        review_sha=SHA,
        review_base=BASE,
        review_model="qwen3.6-27b",
    )
    q.save(regular, "queued")
    # Make the results path a directory so the seeded review fails.
    results_path = q.root / "seeded-reviews.jsonl"
    results_path.parent.mkdir(exist_ok=True)
    results_path.mkdir(exist_ok=True)

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    outcome = tq.review_attempt(q.load("rv-daily-20260102-1"), q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(q.load("rv-daily-20260102-1"), outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    # The regular task should not have been touched by store_local_review.
    assert "local_review" not in q.load("regular-task")
