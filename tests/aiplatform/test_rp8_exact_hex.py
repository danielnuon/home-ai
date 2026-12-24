"""Tests that commit ids ending in a newline are rejected."""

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


class TestExactHex:
    """Newlines appended to hex fields must be rejected."""

    def test_unchanged_cases_return_ten(self) -> None:
        """Ten valid cases produce ten output entries."""
        result = replay_cases.paired_runs(GOOD_CASES)
        assert len(result) == 10

    def test_base_sha_with_newline(self) -> None:
        """Appending newline to base_sha raises ValueError."""
        bad = (GOOD_CASES[0][0], GOOD_CASES[0][1] + "\n", GOOD_CASES[0][2], GOOD_CASES[0][3])
        bad_cases = [bad, *GOOD_CASES[1:]]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad_cases)

    def test_reference_sha_with_newline(self) -> None:
        """Appending newline to reference_sha raises ValueError."""
        bad = (GOOD_CASES[0][0], GOOD_CASES[0][1], GOOD_CASES[0][2] + "\n", GOOD_CASES[0][3])
        bad_cases = [bad, *GOOD_CASES[1:]]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad_cases)

    def test_digest_with_newline(self) -> None:
        """Appending newline to spec_digest raises ValueError."""
        bad = (GOOD_CASES[0][0], GOOD_CASES[0][1], GOOD_CASES[0][2], GOOD_CASES[0][3] + "\n")
        bad_cases = [bad, *GOOD_CASES[1:]]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad_cases)
