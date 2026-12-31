"""Verdict recheck: a replayed review must not attach sandbox proof to a changed subject."""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import pytest
import task_queue as tq

from tests.aiplatform.test_lr6a_review_run import SHA, _review

RECORD: dict[str, Any] = {
    "sha": SHA,
    "verdict": "approve",
    "blocks": False,
    "findings": [],
    "probes": 1,
    "probe_result": {"sha": SHA, "count": 1, "passed": True},
}


def stored(tmp_path: Path, delta: dict[str, Any]) -> dict[str, Any]:
    """Save a good subject with ``delta`` on it, store the verdict and load the subject."""
    q = tq.Queue(tmp_path / "q")
    review = _review(q)
    good = {"state": "review", "sha": SHA, "work_item": "request-a"}
    q.save(tq.new_task("a", {"data_class": "public"}, None) | good | delta, "review")
    q.store_local_review(review, dict(RECORD))
    return q.load("a")


@pytest.mark.parametrize(
    "delta",
    [{"state": "done"}, {"sha": None}, {"work_item": None}, {"data_class": "private"}],
)
def test_done_no_local_review(tmp_path: Path, delta: dict[str, Any]) -> None:
    """One change to the subject is enough to drop the verdict."""
    assert "local_review" not in stored(tmp_path, delta)


def test_empty_delta_keeps_local_review(tmp_path: Path) -> None:
    """An unchanged review subject keeps the verdict attached."""
    assert stored(tmp_path, {})["local_review"] == RECORD
