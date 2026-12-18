"""Tests for the decide function in merge_policy."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "merge_policy.py"
_SPEC = importlib.util.spec_from_file_location("merge_policy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mp
_SPEC.loader.exec_module(mp)

Item = mp.Item
Decision = mp.Decision
ACTIONS = mp.ACTIONS


def item(risk="R0", protected=False, gates=True, ci=True):
    """Helper to create an Item with defaults."""
    return Item(risk=risk, protected=protected, gates_passed=gates, ci_green=ci)


def test_all_good_r0_braked_allow_r1_false():
    """All good R0, braked, allow_r1=False, 0 merges -> merge 'all checks passed'."""
    d = mp.decide(item(risk="R0"), braked=True, merges_today=0, allow_r1=False)
    assert d.action == "merge"
    assert d.reason == "all checks passed"


def test_r2_parks():
    """R2 -> park."""
    d = mp.decide(item(risk="R2"), braked=False, merges_today=0, allow_r1=True)
    assert d.action == "park"
    assert d.reason == "protected path: needs an independent review"


def test_protected_parks():
    """R0 with protected=True -> park."""
    d = mp.decide(item(risk="R0", protected=True), braked=False, merges_today=0, allow_r1=True)
    assert d.action == "park"
    assert d.reason == "protected path: needs an independent review"


def test_r2_failing_gates_still_parks():
    """R2 with failing gates still parks (order)."""
    d = mp.decide(item(risk="R2", gates=False), braked=False, merges_today=0, allow_r1=True)
    assert d.action == "park"
    assert d.reason == "protected path: needs an independent review"


def test_gates_failed():
    """Gates failed -> hold 'local gates not passed'."""
    d = mp.decide(item(gates=False), braked=False, merges_today=0, allow_r1=True)
    assert d.action == "hold"
    assert d.reason == "local gates not passed"


def test_ci_not_green():
    """CI not green -> hold 'waiting for ci'."""
    d = mp.decide(item(ci=False), braked=False, merges_today=0, allow_r1=True)
    assert d.action == "hold"
    assert d.reason == "waiting for ci"


def test_r1_not_allowed():
    """R1 with allow_r1=False -> wait_owner 'R1 auto-merge is off'."""
    d = mp.decide(item(risk="R1"), braked=False, merges_today=0, allow_r1=False)
    assert d.action == "wait_owner"
    assert d.reason == "R1 auto-merge is off"


def test_r1_allowed_braked():
    """R1, allowed, braked -> 'quality brake is on'."""
    d = mp.decide(item(risk="R1"), braked=True, merges_today=0, allow_r1=True)
    assert d.action == "wait_owner"
    assert d.reason == "quality brake is on"


def test_r1_allowed_not_braked():
    """R1 allowed, not braked -> merge."""
    d = mp.decide(item(risk="R1"), braked=False, merges_today=0, allow_r1=True)
    assert d.action == "merge"
    assert d.reason == "all checks passed"


def test_daily_cap_reached():
    """merges_today=10 -> hold 'daily merge cap reached'."""
    d = mp.decide(item(), braked=False, merges_today=10, allow_r1=True)
    assert d.action == "hold"
    assert d.reason == "daily merge cap reached"


def test_daily_cap_not_reached():
    """merges_today=9 -> merge."""
    d = mp.decide(item(), braked=False, merges_today=9, allow_r1=True)
    assert d.action == "merge"
    assert d.reason == "all checks passed"


def test_r1_not_allowed_and_cap_reached():
    """R1, not allowed, and merges_today=10 -> wait_owner (owner rule comes before the cap)."""
    d = mp.decide(item(risk="R1"), braked=False, merges_today=10, allow_r1=False)
    assert d.action == "wait_owner"
    assert d.reason == "R1 auto-merge is off"


def test_unknown_risk_r3():
    """Risk 'R3' raises ValueError."""
    with pytest.raises(ValueError):
        mp.decide(item(risk="R3"), braked=False, merges_today=0, allow_r1=True)


def test_unknown_risk_r0_lowercase():
    """Risk 'r0' raises ValueError."""
    with pytest.raises(ValueError):
        mp.decide(item(risk="r0"), braked=False, merges_today=0, allow_r1=True)


def test_all_actions_in_actions():
    """Every returned action is in ACTIONS."""
    cases = [
        mp.decide(item(risk="R0"), braked=False, merges_today=0, allow_r1=True),
        mp.decide(item(risk="R2"), braked=False, merges_today=0, allow_r1=True),
        mp.decide(item(protected=True), braked=False, merges_today=0, allow_r1=True),
        mp.decide(item(gates=False), braked=False, merges_today=0, allow_r1=True),
        mp.decide(item(ci=False), braked=False, merges_today=0, allow_r1=True),
        mp.decide(item(risk="R1"), braked=False, merges_today=0, allow_r1=False),
        mp.decide(item(risk="R1"), braked=True, merges_today=0, allow_r1=True),
        mp.decide(item(), braked=False, merges_today=10, allow_r1=True),
    ]
    for d in cases:
        assert d.action in ACTIONS
