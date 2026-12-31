"""Tests that a review the Owner cut off does not count as a failed review."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch

SHA, BASE = "a" * 40, "b" * 40
GOOD = patch(_verdict_text("approve", [], []))


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review", "data_class": "public"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str, status: str, still_open: bool
) -> tuple[Any, dict[str, Any]]:
    """One attempt that leaves this patch; returns the queue and the outcome."""
    q = tq.Queue(tmp_path / "q")
    task = tq.new_task("a", {}, None) | {"state": "review", "branch": "local/a", "sha": SHA}
    q.save(task, "review")
    (tmp_path / "patch.diff").write_text(text)
    result = {"task_dir": str(tmp_path), "minutes": 3, "exit_status": status}
    monkeypatch.setattr(tq, "run_agent", lambda *_a: (result, ""))
    monkeypatch.setattr(tq.shim, "window_open", lambda names: still_open and bool(names))
    outcome = tq.execute(q.claim(_review(q)), "origin/main", q)
    return q, outcome


@pytest.mark.parametrize(("text", "status"), [("", "Submitted"), (GOOD, "LimitsExceeded")])
def test_a_closed_window_is_not_the_reviewers_fault(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str, status: str
) -> None:
    """The review is tried again another time, and nothing is stored."""
    q, outcome = _run(monkeypatch, tmp_path, text, status, still_open=False)
    assert (outcome["ok"], outcome["infra"]) == (False, True)
    assert outcome["note"] == "the review window closed"
    q.finish(q.load("rv-a"), outcome)
    assert q.load("rv-a")["state"] == "pending"
    assert "local_review" not in q.load("a")


def test_an_open_window_leaves_the_fault_with_the_reviewer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No verdict while the model was there is a failed try, with advice."""
    _q, outcome = _run(monkeypatch, tmp_path, "", "Submitted", still_open=True)
    assert (outcome["infra"], "review/verdict.md" in outcome["feedback"]) == (False, True)


@pytest.mark.parametrize("still_open", [True, False])
def test_a_finished_review_counts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, still_open: bool
) -> None:
    """A usable verdict from a finished run is kept whatever the window does."""
    _q, outcome = _run(monkeypatch, tmp_path, GOOD, "Submitted", still_open)
    assert (outcome["ok"], outcome["note"]) == (True, "advisory: approve")
