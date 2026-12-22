"""Tests for frame_draft: rendering reviewed framing as a vault idea draft."""

import pytest

from aiplatform.jobs.idea_frame import frame_draft


def test_two_pairs_from_iterator() -> None:
    """Two pairs from an iterator render correctly."""
    result = frame_draft(
        problem="Login fails",
        experiments=[("user exists", "check DB"), ("password correct", "check hash")],
        recommendation="Fix auth",
    )
    assert "## Problem" in result
    assert "## Assumptions and tests" in result
    assert "## Recommendation" in result
    assert "1. user exists" in result
    assert "2. password correct" in result
    assert "   Test: check DB" in result
    assert "   Test: check hash" in result


def test_order_preserved() -> None:
    """Order of experiments is preserved."""
    result = frame_draft(
        problem="P",
        experiments=[("A", "t1"), ("B", "t2"), ("C", "t3")],
        recommendation="R",
    )
    assert result.index("1. A") < result.index("2. B") < result.index("3. C")


def test_blank_problem_raises() -> None:
    """A blank problem raises ValueError."""
    with pytest.raises(ValueError, match="problem must not be blank"):
        frame_draft(problem="", experiments=[("a", "t")], recommendation="r")


def test_blank_recommendation_raises() -> None:
    """A blank recommendation raises ValueError."""
    with pytest.raises(ValueError, match="recommendation must not be blank"):
        frame_draft(problem="p", experiments=[("a", "t")], recommendation="")


def test_empty_experiments_raises() -> None:
    """An empty experiment set raises ValueError."""
    with pytest.raises(ValueError, match="experiments must not be empty"):
        frame_draft(problem="p", experiments=[], recommendation="r")


def test_multiline_assumption_raises() -> None:
    """A multiline assumption raises ValueError."""
    with pytest.raises(ValueError, match="assumption must not contain line breaks"):
        frame_draft(problem="p", experiments=[("a\nb", "t")], recommendation="r")


def test_multiline_test_raises() -> None:
    """A multiline test raises ValueError."""
    with pytest.raises(ValueError, match="test must not contain line breaks"):
        frame_draft(problem="p", experiments=[("a", "t\n1")], recommendation="r")


def test_missing_test_raises() -> None:
    """An experiment with a missing test raises ValueError."""
    with pytest.raises(ValueError, match="test must not be blank"):
        frame_draft(problem="p", experiments=[("a", "")], recommendation="r")


def test_unicode_values() -> None:
    """Unicode in fields is preserved."""
    result = frame_draft(
        problem="日本語の問題",
        experiments=[("仮定", "テスト")],
        recommendation="推奨",
    )
    assert "日本語の問題" in result
    assert "仮定" in result
    assert "テスト" in result
    assert "推奨" in result


def test_stable_headings() -> None:
    """Headings appear in the documented order."""
    result = frame_draft(
        problem="p",
        experiments=[("a", "t")],
        recommendation="r",
    )
    p_idx = result.index("## Problem")
    a_idx = result.index("## Assumptions and tests")
    r_idx = result.index("## Recommendation")
    assert p_idx < a_idx < r_idx


def test_final_newline() -> None:
    """Output ends with exactly one newline."""
    result = frame_draft(
        problem="p",
        experiments=[("a", "t")],
        recommendation="r",
    )
    assert result.endswith("\n")
    assert not result.endswith("\n\n")
