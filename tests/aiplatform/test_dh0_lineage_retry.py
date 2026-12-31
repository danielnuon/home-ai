"""Tests for repair_path.proposal lineage-retry behaviour.

Exercises the proposal function with synthetic event histories to verify
that first steps yield retry_more_steps, retries cost nothing, a second
failure of steps triggers split, a split is counted once for both
siblings, overflow yields split, the third intervention parks, infra
remains backoff, independent roots do not interfere, and conflicting
action IDs raise ValueError.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import repair_path


def _gen(events):
    """Return a fresh generator over *events* each call."""
    return iter(events)


# ---------------------------------------------------------------------------
# First steps -> retry_more_steps
# ---------------------------------------------------------------------------


def test_first_steps_yields_retry_more_steps():
    """First steps failure with zero repairs returns retry_more_steps."""
    events = []
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "retry_more_steps"


# ---------------------------------------------------------------------------
# A retry should cost nothing
# ---------------------------------------------------------------------------


def test_retry_costs_nothing():
    """A retry event does not increment the repair count."""
    events = [("task-1", "a1", "retry")]
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "retry_more_steps"


def test_retry_backoff_costs_nothing():
    """A backoff event does not increment the repair count."""
    events = [("task-1", "a1", "backoff")]
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "retry_more_steps"


# ---------------------------------------------------------------------------
# Second steps -> split via overflow
# ---------------------------------------------------------------------------


def test_second_steps_yields_split():
    """Second steps failure triggers overflow which yields split."""
    events = []
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=True, events=_gen(events)
    )
    assert result == "split"


# ---------------------------------------------------------------------------
# Record a split twice with same action id for both siblings
# ---------------------------------------------------------------------------


def test_split_once_for_both_siblings():
    """Two split events with the same action_id count as one intervention."""
    events = [
        ("task-1", "s1", "split"),
        ("task-1", "s1", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=True, events=_gen(events)
    )
    # Count is 1 (not 2), so overflow -> split (still below MAX_REPAIRS)
    assert result == "split"


# ---------------------------------------------------------------------------
# Next overflow -> split
# ---------------------------------------------------------------------------


def test_overflow_after_one_split_yields_split():
    """After one split, overflow still yields split (count=1 < MAX_REPAIRS)."""
    events = [
        ("task-1", "s1", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="overflow", second_failure=False, events=_gen(events)
    )
    assert result == "split"


# ---------------------------------------------------------------------------
# After a second distinct split, no more steps/check_failed/overflow
# ---------------------------------------------------------------------------


def test_second_distinct_split_parks():
    """After two distinct splits, any further intervention parks."""
    events = [
        ("task-1", "s1", "split"),
        ("task-1", "s2", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "park"


def test_second_distinct_split_parks_overflow():
    """After two distinct splits, overflow also parks."""
    events = [
        ("task-1", "s1", "split"),
        ("task-1", "s2", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="overflow", second_failure=False, events=_gen(events)
    )
    assert result == "park"


def test_second_distinct_split_parks_check_failed():
    """After two distinct splits, check_failed parks."""
    events = [
        ("task-1", "s1", "split"),
        ("task-1", "s2", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="check_failed", second_failure=False, events=_gen(events)
    )
    assert result == "park"


# ---------------------------------------------------------------------------
# Infra remains backoff and an independent root still gets a retry
# ---------------------------------------------------------------------------


def test_infra_remains_backoff():
    """Infra cause always returns backoff regardless of lineage."""
    events = [
        ("task-1", "s1", "split"),
        ("task-1", "s2", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="infra", second_failure=False, events=_gen(events)
    )
    assert result == "backoff"


def test_independent_root_gets_retry():
    """A different root with no history still gets retry_more_steps."""
    events = [
        ("task-1", "s1", "split"),
        ("task-1", "s2", "split"),
    ]
    result = repair_path.proposal(
        root="task-2", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "retry_more_steps"


# ---------------------------------------------------------------------------
# Conflicting reuse of an action ID under different roots raises ValueError
# ---------------------------------------------------------------------------


def test_conflicting_action_id_under_different_roots_raises():
    """Same action_id for different roots raises ValueError."""
    events = [
        ("task-1", "a1", "split"),
        ("task-2", "a1", "split"),
    ]
    with pytest.raises(ValueError):
        repair_path.proposal(
            root="task-1", cause="steps", second_failure=False, events=_gen(events)
        )


def test_conflicting_action_id_different_kind_raises():
    """Same action_id for same root but different kind raises ValueError."""
    events = [
        ("task-1", "a1", "split"),
        ("task-1", "a1", "retry"),
    ]
    with pytest.raises(ValueError):
        repair_path.proposal(
            root="task-1", cause="steps", second_failure=False, events=_gen(events)
        )


# ---------------------------------------------------------------------------
# Validation edge cases
# ---------------------------------------------------------------------------


def test_blank_root_raises():
    """Blank root string raises ValueError."""
    with pytest.raises(ValueError):
        repair_path.proposal(root="", cause="steps", second_failure=False, events=_gen([]))


def test_blank_cause_raises():
    """Blank cause string raises ValueError."""
    with pytest.raises(ValueError):
        repair_path.proposal(root="task-1", cause="", second_failure=False, events=_gen([]))


def test_second_failure_non_bool_raises():
    """Non-bool second_failure raises ValueError."""
    with pytest.raises(ValueError):
        repair_path.proposal(root="task-1", cause="steps", second_failure="yes", events=_gen([]))


# ---------------------------------------------------------------------------
# Fresh generator on each call
# ---------------------------------------------------------------------------


def test_fresh_generator_consumed_each_call():
    """proposal consumes the generator; a second call needs a new one."""
    events = [("task-1", "a1", "retry")]
    gen = _gen(events)
    # First call consumes the generator
    repair_path.proposal(root="task-1", cause="steps", second_failure=False, events=gen)
    # A new generator is needed for another call
    gen2 = _gen(events)
    result = repair_path.proposal(root="task-1", cause="steps", second_failure=False, events=gen2)
    assert result == "retry_more_steps"


# ---------------------------------------------------------------------------
# Outside_paths and no_change causes
# ---------------------------------------------------------------------------


def test_outside_paths_yields_retry_with_files():
    """outside_paths cause returns retry_with_files."""
    result = repair_path.proposal(
        root="task-1", cause="outside_paths", second_failure=False, events=_gen([])
    )
    assert result == "retry_with_files"


def test_no_change_yields_retry_with_message():
    """no_change cause returns retry_with_message."""
    result = repair_path.proposal(
        root="task-1", cause="no_change", second_failure=False, events=_gen([])
    )
    assert result == "retry_with_message"


def test_check_failed_yields_retry_with_output():
    """check_failed cause returns retry_with_output."""
    result = repair_path.proposal(
        root="task-1", cause="check_failed", second_failure=False, events=_gen([])
    )
    assert result == "retry_with_output"


# ---------------------------------------------------------------------------
# spec_error cause
# ---------------------------------------------------------------------------


def test_spec_error_yields_repair_spec():
    """spec_error cause returns repair_spec."""
    result = repair_path.proposal(
        root="task-1", cause="spec_error", second_failure=False, events=_gen([])
    )
    assert result == "repair_spec"


# ---------------------------------------------------------------------------
# Repair spec consumes an intervention
# ---------------------------------------------------------------------------


def test_repair_spec_consumes_intervention():
    """repair_spec kind counts as one intervention."""
    events = [("task-1", "r1", "repair_spec")]
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "retry_more_steps"


def test_repair_spec_then_split_parks():
    """repair_spec plus split uses up both interventions."""
    events = [
        ("task-1", "r1", "repair_spec"),
        ("task-1", "s1", "split"),
    ]
    result = repair_path.proposal(
        root="task-1", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "park"


# ---------------------------------------------------------------------------
# Independent roots do not interfere
# ---------------------------------------------------------------------------


def test_two_roots_independent():
    """Events for two roots are independent."""
    events = [
        ("task-a", "s1", "split"),
        ("task-a", "s2", "split"),
        ("task-b", "s3", "split"),
    ]
    # task-a is at max, but task-b is not
    result = repair_path.proposal(
        root="task-b", cause="steps", second_failure=False, events=_gen(events)
    )
    assert result == "retry_more_steps"
