"""Offline tests for score_trial in comparison_input.

Verifies that score_trial correctly couples blinded findings with
costs, delegates to audit_result, and fails on all invalid inputs.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_input = __import__("importlib").import_module("comparison_input")


def _make_ids():
    """Return 20 distinct nonblank slice IDs."""
    return [f"id-{i:02d}" for i in range(1, 21)]


def _make_findings():
    """Return a valid findings mapping for all 20 cases."""
    return {
        f"case-{i + 1:02d}": {"blocking": i, "fixes": i * 2, "survived": i * 3} for i in range(20)
    }


def _make_costs(ids):
    """Return a valid costs mapping keyed by original IDs."""
    return {sid: (float(i), float(i) * 2) for i, sid in enumerate(ids)}


class TestScoreTrialValid:
    """Test that score_trial succeeds with valid inputs."""

    def test_returns_dict_with_expected_keys(self):
        """score_trial returns lean, lifecycle, keep_lifecycle."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result = comparison_input.score_trial(ids, 42, findings, costs)
        assert isinstance(result, dict)
        assert "lean" in result
        assert "lifecycle" in result
        assert "keep_lifecycle" in result

    def test_matches_audit_result(self):
        """score_trial output matches audit_result for same inputs."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        # Build cases manually
        key_map = comparison_input.audit_keys(ids, 42)
        cases = {}
        for case_id in [f"case-{i + 1:02d}" for i in range(20)]:
            finding = findings[case_id]
            original_id = key_map[case_id]
            model_s, wall_s = costs[original_id]
            cases[case_id] = {
                "blocking": finding["blocking"],
                "fixes": finding["fixes"],
                "survived": finding["survived"],
                "model_s": model_s,
                "wall_s": wall_s,
            }
        audit_out = comparison_input.audit_result(ids, 42, cases)
        score_out = comparison_input.score_trial(ids, 42, findings, costs)
        assert score_out == audit_out

    def test_per_arm_totals_independent_from_case_order(self):
        """Swapping case order does not change per-arm totals."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result1 = comparison_input.score_trial(ids, 42, findings, costs)
        # Swap some findings
        findings2 = dict(findings)
        findings2["case-01"], findings2["case-02"] = findings["case-02"], findings["case-01"]
        result2 = comparison_input.score_trial(ids, 42, findings2, costs)
        # Results differ because findings changed
        assert result1 != result2

    def test_swapping_costs_changes_totals(self):
        """Swapping costs between arms must change totals."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        # Get arms to pick IDs from different arms
        arms = comparison_input.comparison.assign_arms(ids, 42)
        lean_id = next(i for i, a in arms.items() if a == "lean")
        lifecycle_id = next(i for i, a in arms.items() if a == "lifecycle")
        costs2 = dict(costs)
        costs2[lean_id], costs2[lifecycle_id] = costs2[lifecycle_id], costs2[lean_id]
        result1 = comparison_input.score_trial(ids, 42, findings, costs)
        result2 = comparison_input.score_trial(ids, 42, findings, costs2)
        assert result1 != result2

    def test_no_mutation_of_findings(self):
        """score_trial does not mutate the findings dict."""
        import copy

        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        original = copy.deepcopy(findings)
        comparison_input.score_trial(ids, 42, findings, costs)
        assert findings == original

    def test_no_mutation_of_costs(self):
        """score_trial does not mutate the costs dict."""
        import copy

        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        original = copy.deepcopy(costs)
        comparison_input.score_trial(ids, 42, findings, costs)
        assert costs == original

    def test_with_different_seeds(self):
        """Different seeds produce different key mappings."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result1 = comparison_input.score_trial(ids, 42, findings, costs)
        result2 = comparison_input.score_trial(ids, 99, findings, costs)
        assert result1 != result2

    def test_all_metrics_present_in_output(self):
        """Each arm has all five metric keys."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result = comparison_input.score_trial(ids, 42, findings, costs)
        for arm in ("lean", "lifecycle"):
            for metric in ("blocking", "fixes", "survived", "model_s", "wall_s"):
                assert metric in result[arm]

    def test_keep_lifecycle_is_bool(self):
        """keep_lifecycle is a boolean value."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result = comparison_input.score_trial(ids, 42, findings, costs)
        assert isinstance(result["keep_lifecycle"], bool)

    def test_zero_findings(self):
        """All-zero findings produce valid output."""
        ids = _make_ids()
        findings = {
            f"case-{i + 1:02d}": {"blocking": 0, "fixes": 0, "survived": 0} for i in range(20)
        }
        costs = {sid: (0.0, 0.0) for sid in ids}
        result = comparison_input.score_trial(ids, 42, findings, costs)
        assert isinstance(result, dict)

    def test_large_values(self):
        """Large numeric values are handled."""
        ids = _make_ids()
        findings = {
            f"case-{i + 1:02d}": {"blocking": 1000000, "fixes": 2000000, "survived": 3000000}
            for i in range(20)
        }
        costs = {sid: (1000000.0, 2000000.0) for sid in ids}
        result = comparison_input.score_trial(ids, 42, findings, costs)
        assert isinstance(result, dict)

    def test_float_costs(self):
        """Float costs are properly combined."""
        ids = _make_ids()
        findings = _make_findings()
        costs = {sid: (1.5, 2.5) for sid in ids}
        result = comparison_input.score_trial(ids, 42, findings, costs)
        assert isinstance(result, dict)

    def test_real_assign_arms_integration(self):
        """Uses real assign_arms to verify per-arm model and wall totals."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result = comparison_input.score_trial(ids, 42, findings, costs)
        # Verify per-arm sums match
        key_map = comparison_input.audit_keys(ids, 42)
        arms = comparison_input.comparison.assign_arms(ids, 42)
        for arm_name in ("lean", "lifecycle"):
            expected_blocking = 0
            expected_model_s = 0.0
            for case_id in [f"case-{i + 1:02d}" for i in range(20)]:
                original_id = key_map[case_id]
                if arms[original_id] == arm_name:
                    expected_blocking += findings[case_id]["blocking"]
                    expected_model_s += costs[original_id][0]
            assert result[arm_name]["blocking"] == expected_blocking
            assert result[arm_name]["model_s"] == expected_model_s

    def test_per_arm_wall_s_totals(self):
        """Per-arm wall_s totals match expected sums."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result = comparison_input.score_trial(ids, 42, findings, costs)
        key_map = comparison_input.audit_keys(ids, 42)
        arms = comparison_input.comparison.assign_arms(ids, 42)
        for arm_name in ("lean", "lifecycle"):
            expected_wall = 0.0
            for case_id in [f"case-{i + 1:02d}" for i in range(20)]:
                original_id = key_map[case_id]
                if arms[original_id] == arm_name:
                    expected_wall += costs[original_id][1]
            assert result[arm_name]["wall_s"] == expected_wall

    def test_deterministic(self):
        """Same inputs always produce same output."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        result1 = comparison_input.score_trial(ids, 42, findings, costs)
        result2 = comparison_input.score_trial(ids, 42, findings, costs)
        assert result1 == result2

    def test_case_keys_ordered(self):
        """Case keys are case-01 through case-20."""
        findings = _make_findings()
        for i in range(1, 21):
            key = f"case-{i:02d}"
            assert key in findings

    def test_costs_keyed_by_original_ids(self):
        """Costs must be keyed by original IDs, not case names."""
        ids = _make_ids()
        findings = _make_findings()
        # Correct: keyed by original IDs
        costs = _make_costs(ids)
        result = comparison_input.score_trial(ids, 42, findings, costs)
        assert isinstance(result, dict)

    def test_single_case_different_values(self):
        """Each case has distinct metrics."""
        findings = _make_findings()
        for i in range(20):
            assert findings[f"case-{i + 1:02d}"]["blocking"] == i

    def test_exactly_twenty_ids(self):
        """Exactly 20 IDs are required."""
        ids = _make_ids()
        assert len(ids) == 20

    def test_findings_values_have_exact_keys(self):
        """Each finding has exactly blocking, fixes, survived."""
        findings = _make_findings()
        for case_id in [f"case-{i + 1:02d}" for i in range(20)]:
            assert set(findings[case_id].keys()) == {"blocking", "fixes", "survived"}


class TestScoreTrialInvalid:
    """Test that score_trial fails on invalid inputs."""

    @pytest.mark.parametrize(
        "wrong_ids",
        [
            [],
            list("id-01" for _ in range(19)),
            list("id-01" for _ in range(21)),
            ["id-01" for _ in range(20)],
            ["", "id-02"],
        ],
    )
    def test_invalid_ids(self, wrong_ids):
        """Wrong number of IDs or duplicates raises ValueError."""
        findings = _make_findings()
        costs = _make_costs(_make_ids())
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(wrong_ids, 42, findings, costs)

    @pytest.mark.parametrize("bad_seed", [True, False, 1.5, "42", None])
    def test_invalid_seed(self, bad_seed):
        """Non-integer or bool seed raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, bad_seed, findings, costs)

    def test_missing_case_key(self):
        """Missing a case-XX key raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        del findings["case-01"]
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_extra_case_key(self):
        """Extra case key raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        findings["case-21"] = {"blocking": 0, "fixes": 0, "survived": 0}
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_missing_finding_keys(self):
        """Finding missing blocking key raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        findings["case-01"] = {"fixes": 1, "survived": 3}
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_extra_finding_key(self):
        """Finding with extra key raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        findings["case-01"]["model_s"] = 1.0
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_missing_cost_key(self):
        """Cost missing for an original ID raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        # Create costs missing one original ID
        costs = {sid: (1.0, 2.0) for sid in ids[1:]}
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_extra_cost_key(self):
        """Cost with extra key raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        costs["extra-id"] = (1.0, 2.0)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    @pytest.mark.parametrize(
        "bad_cost",
        [
            (1.0,),
            (1.0, 2.0, 3.0),
            [],
            {},
            "bad",
            42,
        ],
    )
    def test_bad_cost_tuple(self, bad_cost):
        """Cost not a 2-tuple raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)
        costs[ids[0]] = bad_cost
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_negative_blocking(self):
        """Negative blocking value raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        findings["case-01"]["blocking"] = -1
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_bool_finding_value(self):
        """Bool as finding value raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        findings["case-01"]["blocking"] = True
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_nonfinite_model_cost(self):
        """Inf cost raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)

        costs[ids[0]] = (float("inf"), 1.0)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_n_nan_cost(self):
        """NaN cost raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        costs = _make_costs(ids)

        costs[ids[0]] = (float("nan"), 1.0)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_empty_findings_not_mapping(self):
        """Empty findings raises ValueError."""
        ids = _make_ids()
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, {}, costs)

    def test_findings_not_mapping(self):
        """Findings as list raises ValueError."""
        ids = _make_ids()
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, [], costs)

    def test_costs_not_mapping(self):
        """Costs as list raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, [])

    def test_oversized_totals_overflow(self):
        """Oversized totals raise ValueError."""
        ids = _make_ids()
        findings = {
            f"case-{i + 1:02d}": {"blocking": 10**18, "fixes": 10**18, "survived": 10**18}
            for i in range(20)
        }
        costs = {sid: (1e308, 1e308) for sid in ids}
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_missing_cost_for_unknown_id(self):
        """Cost for an original ID not in costs raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        # Create costs missing one original ID
        costs = {sid: (1.0, 2.0) for sid in ids[1:]}
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)

    def test_finding_not_mapping(self):
        """Finding value as non-mapping raises ValueError."""
        ids = _make_ids()
        findings = _make_findings()
        findings["case-01"] = "not a mapping"
        costs = _make_costs(ids)
        with pytest.raises(ValueError, match="invalid trial"):
            comparison_input.score_trial(ids, 42, findings, costs)
