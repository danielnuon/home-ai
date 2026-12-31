"""Tests that a review cut short still counts as advice, but never for a work item."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform import test_lr6a_review_run as ex


def _cut_short(
    monkeypatch: pytest.MonkeyPatch, folder: Path, exit_status: str, item: dict[str, Any]
) -> tuple[Any, dict[str, Any]]:
    """A queue whose reviewer wrote a valid approval and then stopped with this status."""
    q = tq.Queue(folder / "q")
    review = ex._review(q)
    subject = tq.new_task("a", {"data_class": "public"}, None)
    q.save(subject | {"state": "review", "sha": ex.SHA} | item, "review")
    ex._agent(monkeypatch, folder, ex.patch(ex._verdict_text("approve", [], [])))
    whole = tq.run_agent

    def stopped(*args: Any) -> tuple[dict[str, Any], str]:
        result, output = whole(*args)
        return result | {"exit_status": exit_status}, output

    monkeypatch.setattr(tq, "run_agent", stopped)
    return q, review


@pytest.mark.parametrize("exit_status", ["LimitsExceeded", "TimeExceeded"])
def test_a_valid_answer_still_counts_as_advice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, exit_status: str
) -> None:
    """Advisory numbers keep the answers of reviews that ran out of steps or time."""
    q, review = _cut_short(monkeypatch, tmp_path, exit_status, {})
    outcome = tq.review_attempt(review, q, tmp_path / "log", {})
    assert outcome["local_review"]["verdict"] == "approve"


@pytest.mark.parametrize("exit_status", ["LimitsExceeded", "TimeExceeded"])
def test_a_work_item_needs_a_submitted_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, exit_status: str
) -> None:
    """An early draft of a verdict must not approve a branch for merging."""
    q, review = _cut_short(monkeypatch, tmp_path, exit_status, {"work_item": "request-a"})
    with pytest.raises(tq.AttemptFailed, match=r"^the review was not submitted$"):
        tq.review_attempt(review, q, tmp_path / "log", {})
