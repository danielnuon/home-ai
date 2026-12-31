"""Verdict recheck: a replayed review must not attach sandbox proof to a changed subject."""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_lr6a_review_run import SHA, _review


def test_done_no_local_review(tmp_path: Path) -> None:
    """State done with sha None drops the verdict."""
    q = tq.Queue(tmp_path / "q")
    task = _review(q)
    subject = tq.new_task("a", {"data_class": "public"}, None) | {
        "state": "done",
        "sha": None,
        "work_item": None,
    }
    q.save(subject, "review")
    record: dict[str, Any] = {
        "sha": SHA,
        "verdict": "approve",
        "blocks": False,
        "findings": [],
        "probes": 1,
        "probe_result": {"sha": SHA, "count": 1, "passed": True},
    }
    q.store_local_review(task, record)
    assert "local_review" not in q.load("a")


def test_empty_delta_keeps_local_review(tmp_path: Path) -> None:
    """An unchanged review subject keeps the verdict attached."""
    q = tq.Queue(tmp_path / "q")
    task = _review(q)
    subject = tq.new_task("a", {"data_class": "public"}, None)
    q.save(subject, "review")
    record: dict[str, Any] = {
        "sha": SHA,
        "verdict": "approve",
        "blocks": False,
        "findings": [],
        "probes": 1,
        "probe_result": {"sha": SHA, "count": 1, "passed": True},
    }
    q.store_local_review(task, record)
    assert q.load("a")["local_review"] == record
