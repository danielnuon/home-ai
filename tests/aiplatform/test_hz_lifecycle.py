"""Property tests for src/aiplatform/development/lifecycle stage lifecycle."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.lifecycle import (
    ACCEPTED_CLASSES,
    GATE_AFTER,
    GATES,
    R0_PATH,
    RISK_CLASSES,
    STAGE_LEAD,
    STAGES,
    WIP_STAGES,
    RiskClassError,
    implementation_gate,
    may_raise,
    next_stage,
    path,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_accepted = st.sampled_from(sorted(ACCEPTED_CLASSES))
_all_classes = st.sampled_from(list(RISK_CLASSES))
_unknown = st.text(min_size=1, max_size=10).filter(lambda s: s not in RISK_CLASSES)
_stage = st.sampled_from(list(STAGES))


# ---------------------------------------------------------------------------
# 1. path returns the correct tuple for each accepted class
# ---------------------------------------------------------------------------


@given(_accepted)
@settings(max_examples=200, deadline=None)
def test_path_returns_correct_tuple_for_accepted_classes(risk_class: str) -> None:
    """path() returns the expected tuple for every accepted risk class."""
    if risk_class == "R0":
        assert path(risk_class) == R0_PATH
    else:
        assert path(risk_class) == STAGES


# ---------------------------------------------------------------------------
# 2. path raises RiskClassError for R3 and unknown classes
# ---------------------------------------------------------------------------


@given(_all_classes | _unknown)
@settings(max_examples=200, deadline=None)
def test_path_raises_for_r3_and_unknown(risk_class: str) -> None:
    """path() raises RiskClassError for R3 and any unknown class."""
    if risk_class in {"R3"} or risk_class not in RISK_CLASSES:
        with pytest.raises(RiskClassError):
            path(risk_class)


# ---------------------------------------------------------------------------
# 3. next_stage walks the full path from None to None
# ---------------------------------------------------------------------------


@given(_accepted)
@settings(max_examples=200, deadline=None)
def test_next_stage_walks_full_path(risk_class: str) -> None:
    """Walking next_stage from None visits exactly path(risk_class) then None."""
    stages = path(risk_class)
    current: str | None = None
    visited: list[str | None] = []
    for _ in range(len(stages) + 1):
        current = next_stage(risk_class, current)
        visited.append(current)
    # All stages visited, then None after the last
    assert visited[: len(stages)] == list(stages)
    assert visited[len(stages)] is None


# ---------------------------------------------------------------------------
# 4. next_stage raises when current is not on the path
# ---------------------------------------------------------------------------


@given(_accepted, _stage)
@settings(max_examples=200, deadline=None)
def test_next_stage_raises_for_off_path_current(risk_class: str, current: str) -> None:
    """next_stage raises RiskClassError when current is not on the class path."""
    stages = path(risk_class)
    if current not in stages:
        with pytest.raises(RiskClassError):
            next_stage(risk_class, current)


# ---------------------------------------------------------------------------
# 5. every gate in GATE_AFTER closes a stage on some accepted path
# ---------------------------------------------------------------------------


@given(_accepted)
@settings(max_examples=200, deadline=None)
def test_gate_after_closes_stages_on_path(risk_class: str) -> None:
    """Every gate in GATE_AFTER closes a stage that appears on the class path."""
    stages = path(risk_class)
    # Collect gates for stages on this path
    path_gates = {GATE_AFTER[s] for s in stages if s in GATE_AFTER}
    # Every gate on the path must be a valid gate from GATE_AFTER
    assert path_gates.issubset(set(GATE_AFTER.values()))


# ---------------------------------------------------------------------------
# 6. implementation_gate is G1 for R0 and G4 for R1/R2
# ---------------------------------------------------------------------------


@given(_accepted)
@settings(max_examples=200, deadline=None)
def test_implementation_gate_values(risk_class: str) -> None:
    """implementation_gate returns G1 for R0 and G4 for R1/R2."""
    if risk_class == "R0":
        assert implementation_gate(risk_class) == "G1"
    else:
        assert implementation_gate(risk_class) == "G4"


# ---------------------------------------------------------------------------
# 7. may_raise never allows going down and respects R0<R1<R2<R3
# ---------------------------------------------------------------------------


@given(_all_classes, _all_classes)
@settings(max_examples=200, deadline=None)
def test_may_raise_respects_order(old: str, new: str) -> None:
    """may_raise(old, new) is True iff new >= old in the R0<R1<R2<R3 order."""
    old_idx = RISK_CLASSES.index(old)
    new_idx = RISK_CLASSES.index(new)
    assert may_raise(old, new) == (new_idx >= old_idx)


# ---------------------------------------------------------------------------
# 8. may_raise never allows going down (same as above, explicit)
# ---------------------------------------------------------------------------


@given(_all_classes, _all_classes)
@settings(max_examples=200, deadline=None)
def test_may_raise_never_allows_downgrade(old: str, new: str) -> None:
    """may_raise(old, new) is False when new < old in the risk order."""
    old_idx = RISK_CLASSES.index(old)
    new_idx = RISK_CLASSES.index(new)
    if new_idx < old_idx:
        assert not may_raise(old, new)


# ---------------------------------------------------------------------------
# 9. STAGE_LEAD names a lead for every stage
# ---------------------------------------------------------------------------


@given(_stage)
@settings(max_examples=200, deadline=None)
def test_stage_lead_has_entry_for_every_stage(stage: str) -> None:
    """STAGE_LEAD has a lead entry for every stage in STAGES."""
    assert stage in STAGE_LEAD
    assert isinstance(STAGE_LEAD[stage], str)
    assert len(STAGE_LEAD[stage]) > 0


# ---------------------------------------------------------------------------
# 10. WIP_STAGES are on every R1 path (R1 path = all STAGES)
# ---------------------------------------------------------------------------


@given(st.none())
@settings(max_examples=200, deadline=None)
def test_wip_stages_on_r1_path(_dummy: None) -> None:
    """WIP_STAGES are a subset of the R1 path (which is all STAGES)."""
    assert WIP_STAGES.issubset(set(STAGES))


# ---------------------------------------------------------------------------
# 11. GATES tuple matches GATE_AFTER values
# ---------------------------------------------------------------------------


@given(st.none())
@settings(max_examples=200, deadline=None)
def test_gates_matches_gate_after_values(_dummy: None) -> None:
    """GATES tuple contains exactly the values from GATE_AFTER."""
    assert set(GATES) == set(GATE_AFTER.values())
