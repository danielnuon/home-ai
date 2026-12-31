"""Tests for the review window closing during the night."""

import datetime
from pathlib import Path

import pytest

import tests.aiplatform.test_rw6c_window_inputs as ex

SEEDS = [ex.tq.seeded_review.Seed(id=f"case-{i}", path="x.py", hide=(), diff="") for i in range(3)]


def _raise_set_window(minutes: int) -> None:
    """Stub that raises on any call."""
    raise AssertionError("set_window called")


@pytest.mark.parametrize("hour,expected", [(2, "closing"), (5, "code")])
def test_night_only_window_closes_at_hour_2(
    hour: int, expected: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The window returns closing at hour 2 but code at hour 5."""
    monkeypatch.setattr(ex.tq.shim, "window_open", lambda names: False)
    monkeypatch.setattr(ex.tq.shim, "set_window", _raise_set_window)
    monkeypatch.setattr(ex.tq.seeded_review, "load_seeds", lambda _root: SEEDS)
    window = ex._window(tmp_path)
    monkeypatch.setattr(window, "_now", lambda: datetime.datetime(2027, 1, 5, hour, 0))
    monkeypatch.setattr(
        window,
        "_settings",
        lambda: ex.review_window.Settings(enabled=True, start_hour=1, hours=4),
    )
    result = window.step(1, False)
    assert result == expected
    assert window.q.tasks() == []
