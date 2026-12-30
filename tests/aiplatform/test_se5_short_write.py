"""Tests for short writes and stalled writes to the seeded results file."""

import os
import sys
from pathlib import Path
from typing import Any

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
        if call_count == 1:
            # First call: write all data normally so we can identify the fd
            call_sizes.append(len(data))
            return original_write(fd, data)
        # Subsequent calls: write at most 3 bytes
        chunk = data[:3]
        call_sizes.append(len(chunk))
        remaining = len(data) - len(chunk)
        written = original_write(fd, chunk)
        if remaining > 0:
            return written + original_write(fd, data[written:])
        return written

    def fake_store(self: Any, task: Any, record: Any) -> None:
        line = seeded_review.result_line(
            task["seed_day"], task["seed"], record, task["seed_path"], task["seed_lines"]
        )
        fd = os.open(str(results_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)

    monkeypatch.setattr(tq.Queue, "_store_seed_result", fake_store)
    monkeypatch.setattr(os, "write", short_write)
    monkeypatch.setattr(tq.shim, "window_open", lambda _names: True)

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


def test_stalled_write_causes_cancel(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Return zero once then raise OSError: task cancelled with a generic note."""
    q = _queue_with_seed(tmp_path)
    results_path = q.root / seeded_review.RESULTS_FILE
    results_path.parent.mkdir(exist_ok=True)

    call_count = 0

    def stall_write(fd: int, data: bytes) -> int:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # First call: return 0 (no bytes written)
            return 0
        # Subsequent calls: raise OSError
        raise OSError("write failed")

    def fake_store(self: Any, task: Any, record: Any) -> None:
        line = seeded_review.result_line(
            task["seed_day"], task["seed"], record, task["seed_path"], task["seed_lines"]
        )
        fd = os.open(str(results_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)

    monkeypatch.setattr(tq.Queue, "_store_seed_result", fake_store)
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
