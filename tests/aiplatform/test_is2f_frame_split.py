"""Tests for the | TEST: split fix in parse_frame."""

import pytest

from aiplatform.jobs.idea_sessions import MAX_ASSUMPTIONS, parse_frame


def test_split_pipe_not_test_stays_in_assumption() -> None:
    """A | not followed by TEST: stays part of the assumption."""
    result = parse_frame("PROBLEM: x\nASSUMPTION: a|b | TEST: c\nRECOMMENDATION: go")
    assert result == ("x", [("a|b", "c")], "go")


def test_no_pipe_test_raises() -> None:
    """No | TEST: means no complete pair; raises ValueError."""
    with pytest.raises(ValueError, match="no assumption"):
        parse_frame("PROBLEM: x\nASSUMPTION: a | foo test: c\nRECOMMENDATION: go")


def test_blank_first_recommendation_raises() -> None:
    """First RECOMMENDATION is blank → ValueError."""
    with pytest.raises(ValueError, match="blank RECOMMENDATION"):
        parse_frame("PROBLEM: x\nASSUMPTION: a | TEST: c\nRECOMMENDATION:\nRECOMMENDATION: go")


def test_blank_first_problem_raises() -> None:
    """First PROBLEM is blank → ValueError, even if later PROBLEM has text."""
    with pytest.raises(ValueError, match="no PROBLEM"):
        parse_frame("PROBLEM:\nPROBLEM: y\nASSUMPTION: a | TEST: b\nRECOMMENDATION: go")


def test_lowercase_extra_spaces_splits() -> None:
    """Lower case with extra spaces splits correctly."""
    result = parse_frame("PROBLEM: x\nASSUMPTION: a  |  test: b\nRECOMMENDATION: go")
    assert result == ("x", [("a", "b")], "go")


def test_no_spaces_splits() -> None:
    """No spaces around | and TEST: still splits."""
    result = parse_frame("PROBLEM: x\nASSUMPTION: a|TEST:b\nRECOMMENDATION: go")
    assert result == ("x", [("a", "b")], "go")


def test_second_pipe_test_stays_in_test() -> None:
    """A second | TEST: stays in the test text."""
    result = parse_frame("PROBLEM: x\nASSUMPTION: a | TEST: b | TEST: c\nRECOMMENDATION: go")
    assert result == ("x", [("a", "b | TEST: c")], "go")


def test_blank_first_problem_with_later_text_raises() -> None:
    """Blank first PROBLEM raises even when a later PROBLEM line has text."""
    with pytest.raises(ValueError, match="no PROBLEM"):
        parse_frame("PROBLEM:\nPROBLEM: y\nASSUMPTION: a | TEST: b\nRECOMMENDATION: go")


def test_later_blank_recommendation_after_good_one_ignored() -> None:
    """A later blank RECOMMENDATION after a good first one does not matter."""
    result = parse_frame("PROBLEM: x\nASSUMPTION: a | TEST: b\nRECOMMENDATION: go\nRECOMMENDATION:")
    assert result == ("x", [("a", "b")], "go")


def test_blank_test_part_skipped_when_complete_pair_follows() -> None:
    """An assumption line with a blank test part is skipped when another complete pair follows."""
    result = parse_frame(
        "PROBLEM: x\nASSUMPTION: a | TEST:\nASSUMPTION: b | TEST: c\nRECOMMENDATION: go"
    )
    assert result == ("x", [("b", "c")], "go")


def test_max_assumptions_keeps_exactly_max() -> None:
    """With MAX_ASSUMPTIONS + 2 complete pairs, exactly MAX_ASSUMPTIONS are kept."""
    pairs = "\n".join(f"ASSUMPTION: a{i} | TEST: t{i}" for i in range(MAX_ASSUMPTIONS + 2))
    result = parse_frame(f"PROBLEM: x\n{pairs}\nRECOMMENDATION: go")
    assert len(result[1]) == MAX_ASSUMPTIONS
    for i in range(MAX_ASSUMPTIONS):
        assert result[1][i] == (f"a{i}", f"t{i}")
