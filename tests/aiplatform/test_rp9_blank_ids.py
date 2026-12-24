"""Tests that blank task_ids raise ValueError."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

replay_cases = importlib.import_module("replay_cases")

# ── synthetic data ──────────────────────────────────────────────────────────

_BASES = [f"{'a' * 39}{i:01x}" for i in range(10)]
_REFS = [f"{'b' * 39}{i:01x}" for i in range(10)]
_DIGESTS = [f"{'c' * 63}{i:01x}" for i in range(10)]

GOOD_CASES: list[tuple[str, str, str, str]] = [
    (f"task-{i:02d}", _BASES[i], _REFS[i], _DIGESTS[i]) for i in range(10)
]


class TestBlankIds:
    """Blank task_ids must raise ValueError."""

    def test_empty_task_id_raises(self) -> None:
        """A case with task_id '' raises ValueError."""
        bad_cases = list(GOOD_CASES)
        bad_cases[0] = ("", _BASES[0], _REFS[0], _DIGESTS[0])
        with pytest.raises(ValueError, match="task_id must be nonblank"):
            replay_cases.paired_runs(bad_cases)

    def test_whitespace_task_id_raises(self) -> None:
        """A case with task_id '  ' raises ValueError."""
        bad_cases = list(GOOD_CASES)
        bad_cases[0] = ("  ", _BASES[0], _REFS[0], _DIGESTS[0])
        with pytest.raises(ValueError, match="task_id must be nonblank"):
            replay_cases.paired_runs(bad_cases)

    def test_duplicate_task_id_raises(self) -> None:
        """A case that repeats the id of the first case raises ValueError."""
        bad_cases = list(GOOD_CASES)
        bad_cases[5] = (bad_cases[0][0], _BASES[5], _REFS[5], _DIGESTS[5])
        with pytest.raises(ValueError, match="duplicate task_id"):
            replay_cases.paired_runs(bad_cases)
