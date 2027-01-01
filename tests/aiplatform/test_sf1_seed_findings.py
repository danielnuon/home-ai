"""What the reviewer said about a planted bug stays on the review's own task (sf1)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform import test_se5_result_failure as fx

NAME = "rv-daily-20260102-1"
SAID = {"file": "src/made_up.py", "line": 7, "severity": "blocking", "why": "a made-up reason"}


def finished(monkeypatch: pytest.MonkeyPatch, root: Path) -> tq.Queue:
    """A queue after one review of a planted bug that made one finding."""
    q = fx._queue_with_seed(root)
    fx._agent(monkeypatch, root, fx.patch(fx._verdict_text("changes", [SAID], [])))
    q.finish(q.load(NAME), tq.review_attempt(q.load(NAME), q, root / "log", {}))
    return q


def test_the_findings_are_kept_on_the_review(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The task has the findings, and not under the key the frontier comparison reads."""
    task = finished(monkeypatch, tmp_path).load(NAME)
    assert task["state"] == "done"
    assert task["seed_review"]["findings"] == [SAID]
    assert "local_review" not in task


def test_the_results_file_still_holds_no_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The line for the brake says only whether the bug was caught."""
    q = finished(monkeypatch, tmp_path)
    assert "made-up" not in (q.root / "seeded-reviews.jsonl").read_text()


def test_brain_gets_no_findings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The export for Brain leaves them out."""
    q = finished(monkeypatch, tmp_path)
    task = q.load(NAME)
    seen = tq.export_task(task, {NAME: task}, q, tq.Hiding({NAME: task}, set(), b"salt", {}))
    assert seen["id"] == NAME
    assert SAID["why"] not in str(seen)
