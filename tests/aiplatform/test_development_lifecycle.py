"""Property and table tests for src/aiplatform/development/lifecycle."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development import lifecycle


def test_next_stage_walks_path():
    """Walking next_stage(rc, None) then next_stage(rc, s) until None gives exactly path(rc)."""
    for rc in ("R0", "R1", "R2"):
        expected = lifecycle.path(rc)
        stages = []
        current = None
        while True:
            s = lifecycle.next_stage(rc, current)
            if s is None:
                break
            stages.append(s)
            current = s
        assert stages == list(expected)


def test_path_stages_in_stages_order():
    """Every stage of path(rc) is in STAGES, in the same relative order."""
    for rc in ("R0", "R1", "R2"):
        p = lifecycle.path(rc)
        for stage in p:
            assert stage in lifecycle.STAGES
        indices = [lifecycle.STAGES.index(s) for s in p]
        assert indices == sorted(indices)


def test_gates_no_duplicates_and_gate_after_subset():
    """GATES has no duplicates and set(GATE_AFTER) <= set(STAGES); D4 and D9 have no gate."""
    assert len(lifecycle.GATES) == len(set(lifecycle.GATES))
    assert set(lifecycle.GATE_AFTER.keys()).issubset(set(lifecycle.STAGES))
    assert "D4" not in lifecycle.GATE_AFTER
    assert "D9" not in lifecycle.GATE_AFTER


def test_stage_lead_has_role_for_every_stage():
    """STAGE_LEAD has a role for every stage in STAGES."""
    for stage in lifecycle.STAGES:
        assert stage in lifecycle.STAGE_LEAD
        assert lifecycle.STAGE_LEAD[stage]


def test_may_raise_hypothesis():
    """may_raise(a, b) matches sorted order of RISK_CLASSES strings."""

    @given(st.sampled_from(lifecycle.RISK_CLASSES), st.sampled_from(lifecycle.RISK_CLASSES))
    @settings(max_examples=50)
    def _check(a, b):
        expected = lifecycle.RISK_CLASSES.index(b) >= lifecycle.RISK_CLASSES.index(a)
        assert lifecycle.may_raise(a, b) == expected
        if a == b:
            assert lifecycle.may_raise(a, a) is True

    _check()


def test_raises_for_invalid_risk_class():
    """path, next_stage and implementation_gate raise RiskClassError for R3 and X."""
    for invalid in ("R3", "X"):
        with pytest.raises(lifecycle.RiskClassError):
            lifecycle.path(invalid)
        with pytest.raises(lifecycle.RiskClassError):
            lifecycle.next_stage(invalid, None)
        with pytest.raises(lifecycle.RiskClassError):
            lifecycle.implementation_gate(invalid)
    with pytest.raises(lifecycle.RiskClassError):
        lifecycle.next_stage("R0", "D2")


def test_implementation_gate_values():
    """implementation_gate is G1 for R0 and G4 for R1 and R2, closing a stage before D4."""
    assert lifecycle.implementation_gate("R0") == "G1"
    assert lifecycle.implementation_gate("R1") == "G4"
    assert lifecycle.implementation_gate("R2") == "G4"
    for rc in ("R0", "R1", "R2"):
        gate = lifecycle.implementation_gate(rc)
        gate_stage_name = next(s for s, g in lifecycle.GATE_AFTER.items() if g == gate)
        path_stages = lifecycle.path(rc)
        assert "D4" in path_stages
        assert path_stages.index(gate_stage_name) < path_stages.index("D4")


def test_accepted_classes_and_wip_stages():
    """ACCEPTED_CLASSES == {R0, R1} and WIP_STAGES are exactly D4 to D7."""
    assert {"R0", "R1"} == lifecycle.ACCEPTED_CLASSES
    assert frozenset({"D4", "D5", "D6", "D7"}) == lifecycle.WIP_STAGES


def test_next_stage_last_is_none():
    """next_stage(rc, path(rc)[-1]) is None for every accepted class."""
    for rc in lifecycle.ACCEPTED_CLASSES:
        last = lifecycle.path(rc)[-1]
        assert lifecycle.next_stage(rc, last) is None
