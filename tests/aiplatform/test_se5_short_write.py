"""Tests for short writes and stalled writes to the seeded results file."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import seeded_review
import task_queue as tq

from tests.aiplatform.test_lr2_read_review import _verdict_text, patch
from tests.aiplatform.test_se5_result_failure import _agent, _queue_with_seed

SHA, BASE = "a" * 40, "b" * 40


def test_short_write_preserves_result(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """At most three bytes per os.write call: result survives with at least two writes."""
    q = _queue_with_seed(tmp_path)
    results_path = q.root / seeded_review.RESULTS_FILE
    results_path.parent.mkdir(exist_ok=True)

    original_write = os.write
    call_count = 0
    call_sizes: list[int] = []

    def short_write(fd: int, data: bytes) -> int:
        nonlocal call_count
        call_count += 1
        if results_path.exists() and os.path.samestat(os.stat(results_path), os.fstat(fd)):
            call_sizes.append(len(data[:3]))
            return original_write(fd, data[:3])
        # For unrelated descriptors delegate the full data
        return original_write(fd, data)

    monkeypatch.setattr(os, "write", short_write)

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    task = q.load("rv-daily-20260102-1")
    outcome = tq.review_attempt(task, q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(task, outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "done"
    assert call_count >= 2
    assert all(size <= 3 for size in call_sizes)
    text = results_path.read_text()
    results, _problems = seeded_review.parse_results(text)
    assert len(results) >= 1
    assert len(results) == 1
    assert not _problems


def test_stalled_write_causes_cancel(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Return zero once then raise OSError: task cancelled with a generic note."""
    q = _queue_with_seed(tmp_path)
    results_path = q.root / seeded_review.RESULTS_FILE
    results_path.parent.mkdir(exist_ok=True)

    original_write = os.write
    call_count = 0

    def stall_write(fd: int, data: bytes) -> int:
        nonlocal call_count
        call_count += 1
        if results_path.exists() and os.path.samestat(os.stat(results_path), os.fstat(fd)):
            if call_count == 1:
                # First call: return 0 (no bytes written)
                return 0
            # Subsequent calls: raise OSError
            raise OSError("write failed")
        # For unrelated descriptors delegate the full data
        return original_write(fd, data)

    monkeypatch.setattr(os, "write", stall_write)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)

    _agent(monkeypatch, tmp_path, patch(_verdict_text("approve", [], [])))
    task = q.load("rv-daily-20260102-1")
    outcome = tq.review_attempt(task, q, tmp_path / "log", {})
    assert outcome["ok"] is True
    q.finish(task, outcome)
    review = q.load("rv-daily-20260102-1")
    assert review["state"] == "cancelled"
    assert review.get("note")
