"""Tests for comparison_input.audit_result error handling.

Verifies that audit_result raises ValueError with the exact message
"invalid input" and no displayed chained exception for all stated edge cases.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
comparison_input = __import__("importlib").import_module("comparison_input")

_SEED = 42
_IDS = [f"private-{i}" for i in range(20)]


def _make_base_cases() -> dict[str, dict[str, int | float]]:
    """Return valid base cases for private-0 to private-19, seed 42."""
    cases: dict[str, dict[str, int | float]] = {}
    for i in range(1, 21):
        cases[f"case-{i:02d}"] = {
            "blocking": i,
            "fixes": i + 1,
            "survived": i + 2,
            "model_s": 10.0 + i,
            "wall_s": 20.0 + i,
        }
    return cases


def _expected_totals() -> dict[str, dict[str, int | float]]:
    """Compute expected aggregate sums for the base cases."""
    key_map = comparison_input.audit_keys(_IDS, _SEED)
    arms = comparison_input.comparison.assign_arms(_IDS, _SEED)
    totals: dict[str, dict[str, int | float]] = {
        "lean": {"blocking": 0, "fixes": 0, "survived": 0, "model_s": 0.0, "wall_s": 0.0},
        "lifecycle": {"blocking": 0, "fixes": 0, "survived": 0, "model_s": 0.0, "wall_s": 0.0},
    }
    cases = _make_base_cases()
    for case_id, metrics in cases.items():
        original_id = key_map[case_id]
        arm = arms[original_id]
        for m in ("blocking", "fixes", "survived", "model_s", "wall_s"):
            totals[arm][m] += metrics[m]
    return totals


class TestAuditResultValidCases:
    """Positive tests for audit_result with valid inputs."""

    def test_valid_ids_seed_and_cases(self) -> None:
        """audit_result succeeds with valid private IDs, seed 42, and base cases."""
        cases = _make_base_cases()
        result = comparison_input.audit_result(_IDS, _SEED, cases)
        expected = _expected_totals()
        assert result["lean"] == expected["lean"]
        assert result["lifecycle"] == expected["lifecycle"]
        assert isinstance(result["keep_lifecycle"], bool)

    def test_valid_returns_only_aggregate_keys(self) -> None:
        """audit_result returns only lean, lifecycle and keep_lifecycle."""
        cases = _make_base_cases()
        result = comparison_input.audit_result(_IDS, _SEED, cases)
        assert set(result.keys()) == {"lean", "lifecycle", "keep_lifecycle"}

    def test_valid_no_leaked_case_keys(self) -> None:
        """audit_result output contains no case-XX keys."""
        cases = _make_base_cases()
        result = comparison_input.audit_result(_IDS, _SEED, cases)
        for key in result:
            assert not key.startswith("case-")

    def test_valid_exact_sums(self) -> None:
        """audit_result returns exact sums for the 20 base cases."""
        cases = _make_base_cases()
        result = comparison_input.audit_result(_IDS, _SEED, cases)
        assert result["lean"]["blocking"] == 99
        assert result["lean"]["fixes"] == 109
        assert result["lean"]["survived"] == 119
        assert result["lean"]["model_s"] == 199.0
        assert result["lean"]["wall_s"] == 299.0
        assert result["lifecycle"]["blocking"] == 111
        assert result["lifecycle"]["fixes"] == 121
        assert result["lifecycle"]["survived"] == 131
        assert result["lifecycle"]["model_s"] == 211.0
        assert result["lifecycle"]["wall_s"] == 311.0

    def test_valid_no_input_mutation(self) -> None:
        """audit_result does not mutate the input cases dict."""
        import copy

        cases = _make_base_cases()
        original = copy.deepcopy(cases)
        comparison_input.audit_result(_IDS, _SEED, cases)
        assert cases == original


class TestAuditResultBoolBlocking:
    """Test blocking=True raises ValueError with no displayed chained exception."""

    def test_bool_blocking_raises_invalid_input(self) -> None:
        """Boolean blocking value raises ValueError('invalid input')."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = True
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_bool_blocking_no_case_key_in_message(self) -> None:
        """Boolean blocking does not leak a case identifier in the message."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = True
        with pytest.raises(ValueError, match=r"^invalid input$") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert "case-01" not in str(exc_info.value)


class TestAuditResultLargeBlocking:
    """Test blocking=10**400 raises ValueError with no displayed chained exception."""

    def test_large_blocking_raises_invalid_input(self) -> None:
        """401-digit blocking count raises ValueError('invalid input')."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = 10**400
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_large_blocking_no_chained_exception(self) -> None:
        """Large blocking does not display a chained exception."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = 10**400
        with pytest.raises(ValueError, match=r"^invalid input$") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None


class TestAuditResultNegativeBlocking:
    """Test blocking=-1 raises ValueError with no displayed chained exception."""

    def test_negative_blocking_raises_invalid_input(self) -> None:
        """Negative blocking value raises ValueError('invalid input')."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = -1
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_negative_blocking_no_case_key_in_message(self) -> None:
        """Negative blocking does not leak a case identifier in the message."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = -1
        with pytest.raises(ValueError, match=r"^invalid input$") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert "case-01" not in str(exc_info.value)


class TestAuditResultStringBlocking:
    """Test blocking='x' raises ValueError with no displayed chained exception."""

    def test_string_blocking_raises_invalid_input(self) -> None:
        """String blocking value raises ValueError('invalid input')."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = "x"
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_string_blocking_no_case_key_in_message(self) -> None:
        """String blocking does not leak a case identifier in the message."""
        cases = _make_base_cases()
        cases["case-01"]["blocking"] = "x"
        with pytest.raises(ValueError, match=r"^invalid input$") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert "case-01" not in str(exc_info.value)


class TestAuditResultNaNWallS:
    """Test wall_s=NaN raises ValueError with no displayed chained exception."""

    def test_nan_wall_s_raises_invalid_input(self) -> None:
        """NaN wall_s raises ValueError('invalid input')."""
        cases = _make_base_cases()
        cases["case-01"]["wall_s"] = float("nan")
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_nan_wall_s_no_case_key_in_message(self) -> None:
        """NaN wall_s does not leak a case identifier in the message."""
        cases = _make_base_cases()
        cases["case-01"]["wall_s"] = float("nan")
        with pytest.raises(ValueError, match=r"^invalid input$") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert "case-01" not in str(exc_info.value)


class TestAuditResultReThrowValueError:
    """Verify that ValueError('invalid input') is always rethrown from None."""

    def test_rethrow_from_none_on_bad_seed(self) -> None:
        """Boolean seed raises ValueError('invalid input') from None."""
        cases = _make_base_cases()
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, True, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_rethrow_from_none_on_missing_case(self) -> None:
        """Missing case key raises ValueError('invalid input') from None."""
        cases = _make_base_cases()
        del cases["case-01"]
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_rethrow_from_none_on_non_mapping_cases(self) -> None:
        """Non-mapping cases raises ValueError('invalid input') from None."""
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, list(_make_base_cases().items()))
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True

    def test_rethrow_from_none_on_non_mapping_metrics(self) -> None:
        """Non-mapping metric dict raises ValueError('invalid input') from None."""
        cases = _make_base_cases()
        cases["case-01"] = [("blocking", 1)]
        with pytest.raises(ValueError, match="invalid input") as exc_info:
            comparison_input.audit_result(_IDS, _SEED, cases)
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True
