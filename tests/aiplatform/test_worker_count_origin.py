"""Tests that worker_setting reports the actual source of the worker count."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def test_missing_file_returns_default(tmp_path: Path) -> None:
    """Missing workers file returns default with 'default' origin."""
    root = tmp_path
    count, origin = tq.worker_setting(root)
    assert count == tq.WORKERS_DEFAULT
    assert origin == "default"


def test_invalid_text_returns_default(tmp_path: Path) -> None:
    """Unreadable workers file returns default with 'default' origin."""
    workers = tmp_path / "workers"
    workers.write_text("not-a-number")
    count, origin = tq.worker_setting(tmp_path)
    assert count == tq.WORKERS_DEFAULT
    assert origin == "default"


def test_zero_returns_default(tmp_path: Path) -> None:
    """Workers value 0 returns default with 'default' origin."""
    workers = tmp_path / "workers"
    workers.write_text("0")
    count, origin = tq.worker_setting(tmp_path)
    assert count == tq.WORKERS_DEFAULT
    assert origin == "default"


def test_value_over_max_returns_default(tmp_path: Path) -> None:
    """Workers value 9 (over MAX) returns default with 'default' origin."""
    workers = tmp_path / "workers"
    workers.write_text("9")
    count, origin = tq.worker_setting(tmp_path)
    assert count == tq.WORKERS_DEFAULT
    assert origin == "default"


def test_valid_value_returns_pinned(tmp_path: Path) -> None:
    """Valid workers value returns its count with 'pinned' origin."""
    workers = tmp_path / "workers"
    workers.write_text("4\n")
    count, origin = tq.worker_setting(tmp_path)
    assert count == 4
    assert origin == "pinned"


def test_valid_value_no_newline_returns_pinned(tmp_path: Path) -> None:
    """Valid workers value without newline returns its count with 'pinned' origin."""
    workers = tmp_path / "workers"
    workers.write_text("8")
    count, origin = tq.worker_setting(tmp_path)
    assert count == 8
    assert origin == "pinned"


def test_explicit_default_returns_pinned(tmp_path: Path) -> None:
    """Explicit default value 2 returns its count with 'pinned' origin."""
    workers = tmp_path / "workers"
    workers.write_text("2")
    count, origin = tq.worker_setting(tmp_path)
    assert count == 2
    assert origin == "pinned"


def test_override_takes_precedence(tmp_path: Path) -> None:
    """Override value takes precedence over valid file with 'override' origin."""
    workers = tmp_path / "workers"
    workers.write_text("4")
    count, origin = tq.worker_setting(tmp_path, override=3)
    assert count == 3
    assert origin == "override"


def test_invalid_override_true_raises(tmp_path: Path) -> None:
    """Override True raises ValueError."""
    with pytest.raises(ValueError):
        tq.worker_setting(tmp_path, override=True)  # type: ignore[arg-type]


def test_invalid_override_zero_raises(tmp_path: Path) -> None:
    """Override 0 raises ValueError."""
    with pytest.raises(ValueError):
        tq.worker_setting(tmp_path, override=0)


def test_invalid_override_nine_raises(tmp_path: Path) -> None:
    """Override 9 (over MAX) raises ValueError."""
    with pytest.raises(ValueError):
        tq.worker_setting(tmp_path, override=9)


def test_file_change_reflected_on_second_call(tmp_path: Path) -> None:
    """Changed workers file is reflected on a second call."""
    workers = tmp_path / "workers"
    workers.write_text("4")
    count1, _ = tq.worker_setting(tmp_path)
    assert count1 == 4
    workers.write_text("3")
    count2, _ = tq.worker_setting(tmp_path)
    assert count2 == 3


def test_worker_setting_does_not_edit_file(tmp_path: Path) -> None:
    """worker_setting does not modify the workers file."""
    workers = tmp_path / "workers"
    workers.write_text("4")
    original = workers.read_bytes()
    tq.worker_setting(tmp_path)
    assert workers.read_bytes() == original
