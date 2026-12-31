"""Tests that a review with LimitsExceeded raises AttemptFailed even with an approve verdict."""

import sys
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform import test_lr6a_review_run as ex

SHA, BASE = "a" * 40, "b" * 40
delta: dict[str, Any] = {}
probe = {"name": "test_one", "code": "def test_one(): assert True"}


def test_review_with_limits_exceeded_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A review whose agent exits with LimitsExceeded raises AttemptFailed."""
    q = tq.Queue(tmp_path / "q")
    review = ex._review(q)
    q.save(
        ex.tq.new_task("a", {"data_class": "public"}, None)
        | {"state": "review", "sha": SHA, "work_item": "request-a"}
        | delta,
        "review",
    )
    monkeypatch.setattr(tq, "_run_review_probes", mock.Mock(return_value=True), raising=False)
    old_run = ex._agent(monkeypatch, tmp_path, ex.patch(ex._verdict_text("approve", [], [probe])))
    wrapped = mock.Mock(side_effect=old_run)
    monkeypatch.setattr(tq, "run_agent", wrapped)
    with pytest.raises(tq.AttemptFailed):
        tq.review_attempt(review, q, tmp_path / "log", {})
    assert not wrapped.called
