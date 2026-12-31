"""Tests that a full reviewer pool or unavailable catalog leaves no calibration work."""

from pathlib import Path

import pytest

import tests.aiplatform.test_rw6c_window_inputs as ex


def test_two_running_reviews_block_calibration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two running review jobs leave no room for seed-based calibration."""
    seeds = [
        ex.tq.seeded_review.Seed(id=f"case-{i}", path="x.py", hide=(), diff="") for i in range(3)
    ]
    monkeypatch.setattr(ex.tq.seeded_review, "load_seeds", lambda _root: seeds)
    window = ex._window(tmp_path)
    window.q.tasks = lambda: [
        {"id": "rv-one", "job": "review", "state": "running"},
        {"id": "rv-two", "job": "review", "state": "running"},
    ]
    assert not window._waiting()
    window.q.tasks = lambda: [
        {"id": "rv-one", "job": "review", "state": "running"},
    ]
    assert window._waiting()


def test_empty_queue_with_unavailable_catalog_waits_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An empty queue with a catalog error means nothing waits."""
    monkeypatch.setattr(
        ex.tq.seeded_review,
        "load_seeds",
        lambda _root: (_ for _ in ()).throw(OSError("no catalog")),
    )
    window = ex._window(tmp_path)
    window.q.tasks = lambda: []
    assert not window._waiting()
