"""Tests that mismatched review identity fields cause cancellation and no seeding."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform import test_se5_result_failure as fx


@pytest.mark.parametrize(
    "field,value",
    [
        ("model", "wrong-reviewer"),
        ("sha", "d" * 40),
    ],
)
def test_wrong_identity_fields_cancel_and_skip_seed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str, value: str
) -> None:
    """Wrong model or sha in local_review: task cancelled, no seeded-reviews.jsonl."""
    q = fx._queue_with_seed(tmp_path)
    fx._agent(monkeypatch, tmp_path, fx.patch(fx._verdict_text("approve", [], [])))
    task = q.load("rv-daily-20260102-1")
    outcome = tq.review_attempt(task, q, tmp_path / "log", {})
    outcome["local_review"][field] = value
    q.finish(task, outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert not (q.root / "seeded-reviews.jsonl").exists()


def test_a_task_without_its_seed_day_is_cancelled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A malformed task ends as cancelled and does not stop the queue."""
    q = fx._queue_with_seed(tmp_path)
    fx._agent(monkeypatch, tmp_path, fx.patch(fx._verdict_text("approve", [], [])))
    task = q.load("rv-daily-20260102-1")
    del task["seed_day"]
    q.finish(task, tq.review_attempt(task, q, tmp_path / "log", {}))
    assert q.load("rv-daily-20260102-1")["state"] == "cancelled"
    assert not (q.root / "seeded-reviews.jsonl").exists()
