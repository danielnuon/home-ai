"""Tests for tokens_per_second in step_line and run_view."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_DIR))


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, _DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tl = _load("timeline")
rx = _load("run_export")

TASK = {"id": "wd1-item-page", "data_class": "public"}


# --- step_line tests ---


def test_step_line_without_speed_has_no_key() -> None:
    """step_line without a speed has no tokens_per_second key."""
    line = tl.step_line(1, "reason", [], [], excerpts=True)
    assert "tokens_per_second" not in line


def test_step_line_with_speed_has_key() -> None:
    """step_line with 41.5 has the tokens_per_second key."""
    line = tl.step_line(1, "reason", [], [], excerpts=True, tokens_per_second=41.5)
    assert line["tokens_per_second"] == 41.5


# --- run_view tests ---


def _make_step(step: int, tokens_per_second: float | None = None) -> dict[str, Any]:
    return tl.step_line(step, "reason", [], [], excerpts=True, tokens_per_second=tokens_per_second)


def _make_final(step: int) -> dict[str, Any]:
    return tl.final_line(step, 0, "")


def test_single_step_exports_speed() -> None:
    """A step written with 41.5 exports 41.5."""
    lines = [_make_step(1, 41.5)]
    view = rx.run_view(TASK, 1, lines, False)
    assert view["tokens_per_second"] == 41.5


def test_two_steps_newer_wins() -> None:
    """Two steps: the newer one's value."""
    lines = [_make_step(1, 10.0), _make_step(2, 41.5)]
    view = rx.run_view(TASK, 1, lines, False)
    assert view["tokens_per_second"] == 41.5


def test_final_after_last_step_does_not_hide_speed() -> None:
    """A closing final line after the last step does not hide the step's speed."""
    lines = [_make_step(1, 41.5), _make_final(1)]
    view = rx.run_view(TASK, 1, lines, False)
    assert view["tokens_per_second"] == 41.5


def test_no_steps_gives_none() -> None:
    """No steps: None."""
    view = rx.run_view(TASK, 1, [], False)
    assert view["tokens_per_second"] is None


def test_line_without_key_gives_none() -> None:
    """A line without the key (an old timeline): None."""
    lines = [{"step": 1, "time": "2024-01-01", "reason": "old"}]
    view = rx.run_view(TASK, 1, lines, False)
    assert view["tokens_per_second"] is None


def test_newest_none_after_older_value_gives_none() -> None:
    """Newest None after an older 40.0: None."""
    lines = [_make_step(1, 40.0), _make_step(2, None)]
    view = rx.run_view(TASK, 1, lines, False)
    assert view["tokens_per_second"] is None


# --- _speed edge cases ---


def _speed(value: Any) -> float | None:
    return rx._speed(value)


def test_speed_invalid_values() -> None:
    """Each of True, '41', 0, -3, 1000.1, nan, inf, []: None."""
    assert _speed(True) is None
    assert _speed("41") is None
    assert _speed(0) is None
    assert _speed(-3) is None
    assert _speed(1000.1) is None
    assert _speed(float("nan")) is None
    assert _speed(float("inf")) is None
    assert _speed([]) is None


def test_speed_valid_values() -> None:
    """1000 and the int 40 pass."""
    assert _speed(1000) == 1000
    assert _speed(40) == 40.0


def test_write_json_accepts_view_for_nan_speed() -> None:
    """write_json accepts the view for a NaN speed.

    It refuses NaN, so the check must have dropped it.
    """
    # _speed drops NaN, so the view will have None, not NaN
    lines = [_make_step(1, float("nan"))]
    view = rx.run_view(TASK, 1, lines, False)
    assert view["tokens_per_second"] is None
    # write_json should accept this without raising
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        rx.write_json(folder, "test.json", view)


def test_restricted_job_not_exported() -> None:
    """A restricted job's file is still not exported."""
    restricted = {"id": "secret-job", "data_class": "restricted"}
    # run_view still produces a view, but export_run returns False
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        export_dir = Path(td)
        result = rx.export_run(export_dir, restricted, 1, Path("/dev/null"), running=False)
        assert result is False
