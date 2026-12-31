"""Tests for comparison_input.audit_result aggregate totals."""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_input = __import__("importlib").import_module("comparison_input")

_SEED = 42
_IDS = [f"id-{i:02d}" for i in range(1, 21)]

_CASES = {
    "case-01": {"blocking": 1, "fixes": 2, "survived": 3, "model_s": 10.0, "wall_s": 20.0},
    "case-02": {"blocking": 2, "fixes": 3, "survived": 4, "model_s": 11.0, "wall_s": 21.0},
    "case-03": {"blocking": 3, "fixes": 4, "survived": 5, "model_s": 12.0, "wall_s": 22.0},
    "case-04": {"blocking": 4, "fixes": 5, "survived": 6, "model_s": 13.0, "wall_s": 23.0},
    "case-05": {"blocking": 5, "fixes": 6, "survived": 7, "model_s": 14.0, "wall_s": 24.0},
    "case-06": {"blocking": 6, "fixes": 7, "survived": 8, "model_s": 15.0, "wall_s": 25.0},
    "case-07": {"blocking": 7, "fixes": 8, "survived": 9, "model_s": 16.0, "wall_s": 26.0},
    "case-08": {"blocking": 8, "fixes": 9, "survived": 10, "model_s": 17.0, "wall_s": 27.0},
    "case-09": {"blocking": 9, "fixes": 10, "survived": 11, "model_s": 18.0, "wall_s": 28.0},
    "case-10": {"blocking": 10, "fixes": 11, "survived": 12, "model_s": 19.0, "wall_s": 29.0},
    "case-11": {"blocking": 11, "fixes": 12, "survived": 13, "model_s": 20.0, "wall_s": 30.0},
    "case-12": {"blocking": 12, "fixes": 13, "survived": 14, "model_s": 21.0, "wall_s": 31.0},
    "case-13": {"blocking": 13, "fixes": 14, "survived": 15, "model_s": 22.0, "wall_s": 32.0},
    "case-14": {"blocking": 14, "fixes": 15, "survived": 16, "model_s": 23.0, "wall_s": 33.0},
    "case-15": {"blocking": 15, "fixes": 16, "survived": 17, "model_s": 24.0, "wall_s": 34.0},
    "case-16": {"blocking": 16, "fixes": 17, "survived": 18, "model_s": 25.0, "wall_s": 35.0},
    "case-17": {"blocking": 17, "fixes": 18, "survived": 19, "model_s": 26.0, "wall_s": 36.0},
    "case-18": {"blocking": 18, "fixes": 19, "survived": 20, "model_s": 27.0, "wall_s": 37.0},
    "case-19": {"blocking": 19, "fixes": 20, "survived": 21, "model_s": 28.0, "wall_s": 38.0},
    "case-20": {"blocking": 20, "fixes": 21, "survived": 22, "model_s": 29.0, "wall_s": 39.0},
}


def _expected_totals() -> dict[str, dict[str, int | float]]:
    """Compute expected per-arm totals for the default cases."""
    import comparison

    arms = comparison.assign_arms(_IDS, _SEED)
    totals: dict[str, dict[str, int | float]] = {
        "lean": {"blocking": 0, "fixes": 0, "survived": 0, "model_s": 0.0, "wall_s": 0.0},
        "lifecycle": {"blocking": 0, "fixes": 0, "survived": 0, "model_s": 0.0, "wall_s": 0.0},
    }
    key_map = comparison_input.audit_keys(_IDS, _SEED)
    for case_id, metrics in _CASES.items():
        original_id = key_map[case_id]
        arm = arms[original_id]
        for m in ("blocking", "fixes", "survived", "model_s", "wall_s"):
            totals[arm][m] += metrics[m]
    return totals


def _make_cases(
    overrides: dict[str, dict[str, int | float]] | None = None,
) -> dict:
    """Return a deep copy of _CASES with optional per-case overrides."""
    cases = copy.deepcopy(_CASES)
    if overrides:
        for key, val in overrides.items():
            cases[key] = dict(val)
    return cases


class TestAuditResultBasic:
    """Basic happy-path tests for audit_result."""

    def test_returns_expected_aggregate(self) -> None:
        """audit_result returns the expected aggregate totals."""
        result = comparison_input.audit_result(_IDS, _SEED, _CASES)
        expected = _expected_totals()
        assert result["lean"] == expected["lean"]
        assert result["lifecycle"] == expected["lifecycle"]
        assert isinstance(result["keep_lifecycle"], bool)

    def test_returns_only_aggregate_keys(self) -> None:
        """audit_result returns only lean, lifecycle and keep_lifecycle."""
        result = comparison_input.audit_result(_IDS, _SEED, _CASES)
        assert set(result.keys()) == {"lean", "lifecycle", "keep_lifecycle"}

    def test_no_leaked_private_keys(self) -> None:
        """audit_result output contains no case-XX keys."""
        result = comparison_input.audit_result(_IDS, _SEED, _CASES)
        for key in result:
            assert not key.startswith("case-")


class TestAuditResultValidation:
    """Input validation tests for audit_result."""

    def test_missing_case_key(self) -> None:
        """Missing a case key raises ValueError."""
        cases = _make_cases()
        del cases["case-01"]
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)

    def test_extra_case_key(self) -> None:
        """Extra case key raises ValueError."""
        cases = _make_cases()
        cases["case-21"] = {
            "blocking": 1,
            "fixes": 1,
            "survived": 1,
            "model_s": 1.0,
            "wall_s": 1.0,
        }
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)

    def test_wrong_metric_keys(self) -> None:
        """Wrong metric keys raise ValueError."""
        cases = _make_cases(
            {
                "case-01": {
                    "blocking": 1,
                    "fixes": 2,
                    "survived": 3,
                    "model_s": 10.0,
                }
            }
        )
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)

    def test_boolean_metric_value(self) -> None:
        """Boolean metric value raises ValueError."""
        cases = _make_cases(
            {
                "case-01": {
                    "blocking": True,
                    "fixes": 2,
                    "survived": 3,
                    "model_s": 10.0,
                    "wall_s": 20.0,
                }
            }
        )
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)

    def test_negative_metric_value(self) -> None:
        """Negative metric value raises ValueError."""
        cases = _make_cases(
            {
                "case-01": {
                    "blocking": -1,
                    "fixes": 2,
                    "survived": 3,
                    "model_s": 10.0,
                    "wall_s": 20.0,
                }
            }
        )
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)

    def test_non_mapping_ids(self) -> None:
        """Non-sequence ids raises ValueError."""
        with pytest.raises(ValueError):
            comparison_input.audit_result("not-a-seq", _SEED, _CASES)

    def test_non_mapping_cases(self) -> None:
        """Non-mapping cases raises ValueError."""
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, list(_CASES.items()))

    def test_non_mapping_metric_dict(self) -> None:
        """Non-mapping metric dict raises ValueError."""
        cases = _make_cases({"case-01": [("blocking", 1)]})
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)

    def test_invalid_seed(self) -> None:
        """Boolean seed raises ValueError."""
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, True, _CASES)

    def test_wrong_ids_count(self) -> None:
        """Wrong number of ids raises ValueError."""
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS[:10], _SEED, _CASES)

    def test_infinite_model_s(self) -> None:
        """Non-finite metric raises ValueError."""
        cases = _make_cases(
            {
                "case-01": {
                    "blocking": 1,
                    "fixes": 2,
                    "survived": 3,
                    "model_s": float("inf"),
                    "wall_s": 20.0,
                }
            }
        )
        with pytest.raises(ValueError):
            comparison_input.audit_result(_IDS, _SEED, cases)


class TestAuditResultThresholds:
    """Threshold behavior tests for audit_result."""

    def test_2x_model_s_ratio(self) -> None:
        """keep_lifecycle is False when lifecycle model_s > 2*lean model_s."""
        # Lean cases: case-01, case-03, case-05, case-06, case-09,
        #             case-10, case-14, case-15, case-17, case-19
        # Lifecycle cases: case-02, case-04, case-07, case-08, case-11,
        #                  case-12, case-13, case-16, case-18, case-20
        lean_vals = {
            "case-01": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-03": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-05": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-06": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-09": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-10": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-14": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-15": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-17": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
            "case-19": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 5.0, "wall_s": 1.0},
        }
        lifecycle_vals = {
            "case-02": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-04": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-07": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-08": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-11": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-12": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-13": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-16": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-18": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
            "case-20": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 12.0, "wall_s": 1.0},
        }
        cases: dict[str, dict[str, int | float]] = {}
        cases.update(lifecycle_vals)
        cases.update(lean_vals)
        result = comparison_input.audit_result(_IDS, _SEED, cases)
        # lean model_s = 10*5=50, lifecycle model_s = 10*12=120
        # 120 > 100 and blocking equal => keep_lifecycle = False
        assert result["keep_lifecycle"] is False

    def test_below_2x_model_s_ratio(self) -> None:
        """keep_lifecycle is True when lifecycle model_s <= 2*lean model_s."""
        lean_vals = {
            "case-01": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-03": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-05": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-06": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-09": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-10": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-14": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-15": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-17": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
            "case-19": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 10.0, "wall_s": 1.0},
        }
        lifecycle_vals = {
            "case-02": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-04": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-07": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-08": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-11": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-12": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-13": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-16": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-18": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
            "case-20": {"blocking": 1, "fixes": 1, "survived": 1, "model_s": 15.0, "wall_s": 1.0},
        }
        cases: dict[str, dict[str, int | float]] = {}
        cases.update(lifecycle_vals)
        cases.update(lean_vals)
        result = comparison_input.audit_result(_IDS, _SEED, cases)
        # lean model_s = 10*10=100, lifecycle model_s = 10*15=150
        # 150 > 200 is False, so keep_lifecycle = True
        assert result["keep_lifecycle"] is True


class TestAuditResultNoMutation:
    """Tests that audit_result does not mutate inputs."""

    def test_does_not_mutate_cases(self) -> None:
        """audit_result does not mutate the cases dict."""
        original = copy.deepcopy(_CASES)
        comparison_input.audit_result(_IDS, _SEED, _CASES)
        assert original == _CASES

    def test_does_not_mutate_ids(self) -> None:
        """audit_result does not mutate the ids list."""
        original = copy.deepcopy(_IDS)
        comparison_input.audit_result(_IDS, _SEED, _CASES)
        assert original == _IDS
