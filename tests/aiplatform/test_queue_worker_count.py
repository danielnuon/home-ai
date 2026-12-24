"""Tests for the queue's worker-count setting (``<root>/workers``, R-64)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue


def test_missing_file_gives_default(tmp_path: Path) -> None:
    """No setting file: two workers."""
    assert task_queue.worker_count(tmp_path) == 2


@pytest.mark.parametrize(("text", "expected"), [("4\n", 4), (" 3 ", 3), ("1", 1), ("8", 8)])
def test_valid_counts(tmp_path: Path, text: str, expected: int) -> None:
    """A whole number from 1 to 8 is used as written."""
    (tmp_path / "workers").write_text(text)
    assert task_queue.worker_count(tmp_path) == expected


@pytest.mark.parametrize("text", ["0", "9", "-1", "four", "", "2.5"])
def test_invalid_counts_fall_back(tmp_path: Path, text: str) -> None:
    """Out of range or not a whole number: the default, never a crash."""
    (tmp_path / "workers").write_text(text)
    assert task_queue.worker_count(tmp_path) == 2


def test_limits_match_the_benchmark() -> None:
    """The cap is the batch size the worker plist sets."""
    assert task_queue.WORKERS_DEFAULT == 2
    assert task_queue.WORKERS_MAX == 8
    plist = Path(__file__).resolve().parents[2] / "launchd" / "com.aiplatform.mlx-worker.plist"
    text = plist.read_text()
    assert "<string>--batch-decode</string>" in text
    assert "<string>--batch-streams</string>\n    <string>8</string>" in text
