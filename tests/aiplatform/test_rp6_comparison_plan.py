"""Offline tests for replay_cases.paired_runs."""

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


class TestPairedRuns:
    """Test paired_runs behaviour."""

    def test_returns_ten_entries(self) -> None:
        """Exactly ten output entries."""
        result = replay_cases.paired_runs(GOOD_CASES)
        assert len(result) == 10

    def test_first_five_cases_used(self) -> None:
        """Only the first five cases appear in output."""
        result = replay_cases.paired_runs(GOOD_CASES)
        used_ids = {r[0] for r in result}
        assert used_ids == {f"task-{i:02d}" for i in range(5)}

    def test_two_engines_per_case(self) -> None:
        """Each case yields two distinct engines."""
        result = replay_cases.paired_runs(GOOD_CASES)
        for i in range(5):
            engines = {result[2 * i][1], result[2 * i + 1][1]}
            assert engines == {"mini-swe-agent", "opencode"}

    def test_deterministic_alternation(self) -> None:
        """mini-swe-agent always runs first by default."""
        result = replay_cases.paired_runs(GOOD_CASES)
        for i in range(5):
            assert result[2 * i][1] == "mini-swe-agent"
            assert result[2 * i + 1][1] == "opencode"

    def test_no_reference_leakage(self) -> None:
        """Reference shas never appear in output."""
        result = replay_cases.paired_runs(GOOD_CASES)
        for r in result:
            assert r[2] in _BASES[:5]
            assert r[2] not in _REFS

    def test_reverse_first(self) -> None:
        """Opencode runs first when reverse_first is True."""
        result = replay_cases.paired_runs(GOOD_CASES, reverse_first=True)
        for i in range(5):
            assert result[2 * i][1] == "opencode"
            assert result[2 * i + 1][1] == "mini-swe-agent"

    def test_invalid_count_too_few(self) -> None:
        """Rejects fewer than ten cases."""
        with pytest.raises(ValueError):
            replay_cases.paired_runs(GOOD_CASES[:9])

    def test_invalid_count_too_many(self) -> None:
        """Rejects more than ten cases."""
        with pytest.raises(ValueError):
            replay_cases.paired_runs([*GOOD_CASES, GOOD_CASES[0]])

    def test_invalid_trailing_data(self) -> None:
        """Rejects eleven valid cases."""
        with pytest.raises(ValueError):
            replay_cases.paired_runs([*GOOD_CASES, ("extra", "a" * 40, "b" * 40, "c" * 64)])

    def test_duplicate_task_ids(self) -> None:
        """Rejects duplicate task ids."""
        dup = [*GOOD_CASES[:9], GOOD_CASES[0]]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(dup)

    def test_non_bool_reverse_first(self) -> None:
        """Rejects non-bool reverse_first."""
        with pytest.raises(ValueError):
            replay_cases.paired_runs(GOOD_CASES, reverse_first=1)

    def test_blank_task_id(self) -> None:
        """Rejects blank task id."""
        bad = [*GOOD_CASES[:9], ("", "a" * 40, "b" * 40, "c" * 64)]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad)

    def test_identical_base_and_ref(self) -> None:
        """Rejects identical base and reference shas."""
        bad = [*GOOD_CASES[:9], ("task-99", "a" * 40, "a" * 40, "c" * 64)]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad)

    def test_uppercase_hex_rejected(self) -> None:
        """Rejects uppercase hex in base_sha."""
        bad = [*GOOD_CASES[:9], ("task-99", "A" * 40, "b" * 40, "c" * 64)]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad)

    def test_wrong_digest_length(self) -> None:
        """Rejects spec_digest that is not 64 hex chars."""
        bad = [*GOOD_CASES[:9], ("task-99", "a" * 40, "b" * 40, "c" * 63)]
        with pytest.raises(ValueError):
            replay_cases.paired_runs(bad)

    def test_paired_equivalence(self) -> None:
        """Two identical inputs produce identical outputs."""
        r1 = replay_cases.paired_runs(GOOD_CASES)
        r2 = replay_cases.paired_runs(GOOD_CASES)
        assert r1 == r2
