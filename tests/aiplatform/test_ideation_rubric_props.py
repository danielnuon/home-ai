"""Hypothesis property tests for src/aiplatform/ideation/rubric.py (spec 16.6)."""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.ideation import rubric

SCORES = st.fixed_dictionaries({name: st.integers(0, 3) for name in rubric.DIMENSIONS})
ASSUMPTIONS = st.lists(
    st.builds(
        rubric.Assumption,
        id=st.from_regex(r"A-[0-9A-F]{6}", fullmatch=True),
        impact=st.sampled_from(rubric.IMPACTS),
        grade=st.sampled_from(rubric.GRADES),
        accepted_by_owner=st.booleans(),
    ),
    max_size=6,
)


@given(SCORES, ASSUMPTIONS)
def test_readiness_total_and_min_dimension(scores, assumptions):
    """readiness().total equals sum of scores and min_dimension equals min of scores."""
    r = rubric.readiness(scores, assumptions)
    assert r.total == sum(scores.values())
    assert r.min_dimension == min(scores.values())


@given(SCORES, ASSUMPTIONS)
def test_passes_matches_oracle(scores, assumptions):
    """Passes is True exactly when scores pass and no bad assumptions exist."""
    r = rubric.readiness(scores, assumptions)
    min_ok = min(scores.values()) >= 2  # spec 16.6, not the constant under test
    total_ok = sum(scores.values()) >= 24  # spec 16.6
    no_bad_assumptions = all(
        not (a.impact == "high" and a.grade in ("E0", "E1") and not a.accepted_by_owner)
        for a in assumptions
    )
    expected = min_ok and total_ok and no_bad_assumptions
    assert r.passes == expected


@given(SCORES, ASSUMPTIONS)
def test_passes_equivalent_to_empty_reasons(scores, assumptions):
    """Passes is True exactly when reasons is empty."""
    r = rubric.readiness(scores, assumptions)
    assert r.passes == (r.reasons == ())


@given(SCORES, ASSUMPTIONS)
def test_raise_score_never_turns_pass_to_fail(scores, assumptions):
    """Raising any one score below 3 never turns a pass into a fail."""
    r = rubric.readiness(scores, assumptions)
    for dim in rubric.DIMENSIONS:
        if scores[dim] < 3:
            raised = {**scores, dim: scores[dim] + 1}
            r2 = rubric.readiness(raised, assumptions)
            if r.passes:
                assert r2.passes


@given(SCORES, ASSUMPTIONS)
def test_accept_all_assumptions_never_turns_pass_to_fail(scores, assumptions):
    """Accepting every assumption never turns a pass into a fail and leaves only score reasons."""
    r = rubric.readiness(scores, assumptions)
    accepted = [replace(a, accepted_by_owner=True) for a in assumptions]
    r2 = rubric.readiness(scores, accepted)
    if r.passes:
        assert r2.passes
    for reason in r2.reasons:
        assert not reason.startswith("A-")


@given(SCORES, ASSUMPTIONS)
def test_a_reasons_count_equals_failing_assumptions(scores, assumptions):
    """The number of reasons starting with 'A-' equals the number of failing assumptions."""
    r = rubric.readiness(scores, assumptions)
    a_reasons = [reason for reason in r.reasons if reason.startswith("A-")]
    failing = [
        a
        for a in assumptions
        if a.impact == "high"
        and not rubric.grade_at_least(a.grade, rubric.REQUIRED_GRADE)
        and not a.accepted_by_owner
    ]
    assert len(a_reasons) == len(failing)


@given(st.permutations(rubric.DIMENSIONS))
def test_check_scores_returns_dimensions_order(dim_order):
    """check_scores returns keys in DIMENSIONS order for any input key order."""
    scores = {name: 3 for name in dim_order}
    result = rubric.check_scores(scores)
    assert list(result.keys()) == list(rubric.DIMENSIONS)


@given(st.integers().filter(lambda n: not 0 <= n <= 3))
def test_out_of_range_score_raises(score):
    """Any score outside 0-3 in any one dimension raises RubricError."""
    scores = {name: 3 for name in rubric.DIMENSIONS}
    scores["problem_clarity"] = score
    with pytest.raises(rubric.RubricError):
        rubric.check_scores(scores)


def test_pass_boundaries_follow_16_6() -> None:
    """A total of 23 fails and 24 passes; one dimension at 1 fails even with a high total."""
    twos = dict.fromkeys(rubric.DIMENSIONS, 2)
    names = list(rubric.DIMENSIONS)
    assert not rubric.readiness(twos | dict.fromkeys(names[:3], 3), []).passes
    assert rubric.readiness(twos | dict.fromkeys(names[:4], 3), []).passes
    threes = dict.fromkeys(rubric.DIMENSIONS, 3)
    assert not rubric.readiness(threes | {names[0]: 1}, []).passes
