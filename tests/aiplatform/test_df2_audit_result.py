"""Test audit_result end-to-end with synthetic slices."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib
import random

import pytest

comparison = importlib.import_module("comparison")
comparison_input = importlib.import_module("comparison_input")

_METRICS = ("blocking", "fixes", "survived", "model_s", "wall_s")
BASE = {"blocking": 2, "fixes": 1, "survived": 0, "model_s": 50.0, "wall_s": 100.0}


def _ids():
    """Twenty distinct synthetic slice IDs."""
    return [f"slice-{i:02d}" for i in range(20)]


def _build_cases(ids, seed, obs):
    """Build cases dict from observations using audit_keys mapping."""
    key_map = comparison_input.audit_keys(ids, seed)
    return {cid: obs[key_map[cid]] for cid in key_map}


def _expected_sums(ids, seed, obs):
    """Derive expected sums from arm budgets directly."""
    arms = comparison.assign_arms(ids, seed)
    return {
        arm: {m: sum(obs[s][m] for s, a in arms.items() if a == arm) for m in _METRICS}
        for arm in ("lean", "lifecycle")
    }


def test_audit_result_keeps_lifecycle_one_fewer_blocker():
    """keep_lifecycle is True when lifecycle has one fewer blocker."""
    ids = _ids()
    arms = comparison.assign_arms(ids, 42)
    obs = {
        sid: dict(BASE)
        if arms[sid] == "lean"
        else {"blocking": 1, "fixes": 1, "survived": 0, "model_s": 50.0, "wall_s": 100.0}
        for sid in ids
    }
    result = comparison_input.audit_result(ids, 42, _build_cases(ids, 42, obs))
    expected = _expected_sums(ids, 42, obs)
    for arm in ("lean", "lifecycle"):
        for m in _METRICS:
            assert result[arm][m] == expected[arm][m]
    assert result["keep_lifecycle"] is True


def test_audit_result_rejects_lifecycle_3x_cost():
    """keep_lifecycle is False when equal blockers but 3x cost."""
    ids = _ids()
    arms = comparison.assign_arms(ids, 42)
    obs = {
        sid: dict(BASE)
        if arms[sid] == "lean"
        else {"blocking": 2, "fixes": 1, "survived": 0, "model_s": 150.0, "wall_s": 300.0}
        for sid in ids
    }
    result = comparison_input.audit_result(ids, 42, _build_cases(ids, 42, obs))
    expected = _expected_sums(ids, 42, obs)
    for arm in ("lean", "lifecycle"):
        for m in _METRICS:
            assert result[arm][m] == expected[arm][m]
    assert result["keep_lifecycle"] is False


def test_audit_result_rejects_lifecycle_2x_time_equal_defects():
    """keep_lifecycle is False when exactly twice the model_s with equal defects."""
    ids = _ids()
    arms = comparison.assign_arms(ids, 42)
    obs = {
        sid: dict(BASE)
        if arms[sid] == "lean"
        else {"blocking": 2, "fixes": 1, "survived": 0, "model_s": 101.0, "wall_s": 100.0}
        for sid in ids
    }
    result = comparison_input.audit_result(ids, 42, _build_cases(ids, 42, obs))
    expected = _expected_sums(ids, 42, obs)
    for arm in ("lean", "lifecycle"):
        for m in _METRICS:
            assert result[arm][m] == expected[arm][m]
    assert result["keep_lifecycle"] is False


def test_audit_result_reversed_input():
    """Reversed input yields the same result."""
    ids = _ids()
    cases = {f"case-{i + 1:02d}": dict(BASE) for i in range(20)}
    assert comparison_input.audit_result(ids, 42, cases) == comparison_input.audit_result(
        list(reversed(ids)), 42, cases
    )


def test_audit_result_shuffled_case_order():
    """Shuffled case dict keys still produce the same result."""
    ids = _ids()
    cases = {f"case-{i + 1:02d}": dict(BASE) for i in range(20)}
    result = comparison_input.audit_result(ids, 42, cases)
    shuffled_keys = list(cases.keys())
    random.seed(99)
    random.shuffle(shuffled_keys)
    result2 = comparison_input.audit_result(ids, 42, {k: cases[k] for k in shuffled_keys})
    assert result == result2


def test_audit_result_unknown_case_rejected():
    """An unknown case key raises ValueError."""
    bad_cases = {f"case-{i + 1:02d}": dict(BASE) for i in range(20)}
    bad_cases["case-99"] = bad_cases.pop("case-01")
    with pytest.raises(ValueError):
        comparison_input.audit_result(_ids(), 42, bad_cases)


def test_audit_result_private_id_rejected():
    """A private id replacing an anonymous key raises ValueError."""
    ids = _ids()
    cases = {f"case-{i + 1:02d}": dict(BASE) for i in range(20)}
    cases["private-secret-id"] = cases.pop("case-01")
    with pytest.raises(ValueError):
        comparison_input.audit_result(ids, 42, cases)


def test_audit_result_sums_and_keys():
    """Output has exactly lean, lifecycle, keep_lifecycle with five metrics each."""
    cases = {f"case-{i + 1:02d}": dict(BASE) for i in range(20)}
    result = comparison_input.audit_result(_ids(), 42, cases)
    assert set(result.keys()) == {"lean", "lifecycle", "keep_lifecycle"}
    for arm in ("lean", "lifecycle"):
        assert set(result[arm].keys()) == set(_METRICS)


def test_audit_keys_returns_twenty():
    """audit_keys returns a mapping of exactly twenty case IDs."""
    key_map = comparison_input.audit_keys(_ids(), 42)
    assert len(key_map) == 20
    assert set(key_map.keys()) == {f"case-{i + 1:02d}" for i in range(20)}
