"""Tests that review_attempt leaves probes advisory for an ineligible item."""

import sys
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform import test_lr6a_review_run as ex

probe = {"name": "test_one", "code": "def test_one(): assert True"}
OK = [
    {"sha": ex.BASE},
    {"sha": None},
    {"state": "pending"},
    {"state": "done"},
    {"data_class": "private"},
    {"work_item": "../bad"},
    {"work_item": None},
]


@pytest.mark.parametrize("delta", OK)
def test_stale_subject_advisory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, delta: dict[str, Any]
) -> None:
    """The review is advisory when the item is ineligible or stale."""
    q = tq.Queue(tmp_path / "q")
    review = ex._review(q)
    q.save(
        ex.tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": ex.SHA, "work_item": "request-a"}
        | delta,
        "review",
    )
    ex._agent(monkeypatch, tmp_path, ex.patch(ex._verdict_text("approve", [], [probe])))
    mock = Mock(return_value=True)
    monkeypatch.setattr(tq, "_run_review_probes", mock, raising=False)
    result = tq.review_attempt(review, q, tmp_path / "log", {})
    assert not mock.called
    assert result["local_review"]["probes"] == 1
    assert "probe_result" not in result["local_review"]


def test_stale_subject_seed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An unchanged subject with a seed is also advisory."""
    q = tq.Queue(tmp_path / "q")
    review = ex._review(q)
    review["seed"] = "test-seed"
    q.save(
        ex.tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": ex.SHA, "work_item": "request-a"},
        "review",
    )
    ex._agent(monkeypatch, tmp_path, ex.patch(ex._verdict_text("approve", [], [probe])))
    mock = Mock(return_value=True)
    monkeypatch.setattr(tq, "_run_review_probes", mock, raising=False)
    result = tq.review_attempt(review, q, tmp_path / "log", {})
    assert not mock.called
    assert result["local_review"]["probes"] == 1
    assert "probe_result" not in result["local_review"]


@pytest.mark.parametrize("delta", [{"review_sha": None}, {"data_class": "private"}])
def test_stale_subject_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, delta: dict[str, Any]
) -> None:
    """A missing sha or private data_class raises AttemptFailed."""
    q = tq.Queue(tmp_path / "q")
    review = ex._review(q) | delta
    q.save(
        ex.tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": ex.SHA, "work_item": "request-a"},
        "review",
    )
    ex._agent(monkeypatch, tmp_path, ex.patch(ex._verdict_text("approve", [], [probe])))
    mock = Mock(return_value=True)
    monkeypatch.setattr(tq, "_run_review_probes", mock, raising=False)
    with pytest.raises(tq.AttemptFailed):
        tq.review_attempt(review, q, tmp_path / "log", {})
    assert not mock.called
