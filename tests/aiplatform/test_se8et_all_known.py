"""Tests that _waiting becomes False once all seeded reviews are known."""

import datetime
from pathlib import Path

import pytest

import tests.aiplatform.test_rw6c_window_inputs as ex


def test_all_known_reviews_clear_waiting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """_waiting is True while seeds are due, then False once all are in the queue."""
    seeds = [
        ex.tq.seeded_review.Seed(id=f"case-{i}", path="x.py", hide=(), diff="") for i in range(3)
    ]
    monkeypatch.setattr(ex.tq.seeded_review, "load_seeds", lambda _root: seeds)

    window = ex._window(tmp_path)
    now = datetime.datetime(2027, 1, 5, 2)
    monkeypatch.setattr(window, "_now", lambda: now)

    pairs = ex.tq.seeded_review.due([s.id for s in seeds], now.date(), set(), 3)
    assert len(pairs) == 3

    rows: list[dict] = []
    monkeypatch.setattr(window.q, "tasks", lambda: rows)

    assert window._waiting() is True

    for task_id, _ in pairs[:2]:
        rows.append(
            {
                "id": ex.tq.review_job.review_id(task_id),
                "job": "review",
                "state": "done",
            }
        )
    assert window._waiting() is True

    rows.append(
        {
            "id": ex.tq.review_job.review_id(pairs[2][0]),
            "job": "review",
            "state": "done",
        }
    )
    assert window._waiting() is False
