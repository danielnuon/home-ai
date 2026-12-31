"""Boundary tests for suggestion_feedback.feedback (spec v2 section 15.6)."""

import random
from datetime import date, timedelta

from aiplatform.jobs.suggestion_feedback import FeedbackDay, feedback


def _make_days(counts: list[tuple[int, int, int, int]], base: date) -> list[FeedbackDay]:
    """Build FeedbackDay list from (shown, approved, dismissed, undone) tuples."""
    return [
        FeedbackDay(day=base + timedelta(days=i), shown=s, approved=a, dismissed=d, undone=u)
        for i, (s, a, d, u) in enumerate(counts)
    ]


def test_leap_year_window_includes_feb_29() -> None:
    """Leap year window includes Feb 29 and all 14 days are present."""
    # Window: Feb 16-29 2024 (14 days ending yesterday Feb 29)
    base = date(2024, 2, 16)
    days = _make_days(
        [(10, 2, 8, 0)] * 14,
        base,
    )
    result = feedback(iter(days), date(2024, 3, 1))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 28
    assert result.slow is False


def test_new_year_boundary_window() -> None:
    """Window spans New Year with all 14 days present."""
    base = date(2025, 1, 8)
    days = _make_days(
        [(10, 2, 8, 0)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 22))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 28
    assert result.dismissed == 112
    assert result.undone == 0


def test_shuffled_single_use_iterator() -> None:
    """Shuffled single-use iterator produces the same totals."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 14,
        base,
    )
    shuffled = list(reversed(days))

    def gen() -> FeedbackDay:
        yield from shuffled

    result = feedback(gen(), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 28


def test_all_approved_then_undone() -> None:
    """All approved then undone: approved and undone fields separate."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 5, 5, 5)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 70
    assert result.undone == 70
    assert result.dismissed == 70
    assert result.slow is False


def test_dismissed_only_window() -> None:
    """All dismissed: no approvals means slow."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 0, 10, 0)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 0
    assert result.dismissed == 140
    assert result.slow is True


def test_open_unapproved_window() -> None:
    """Open (unapproved, un-dismissed) feedback is slow."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 0, 0, 0)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 0
    assert result.slow is True


def test_exactly_one_fifth_not_slow() -> None:
    """Exactly 1/5 approved is not slow."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.slow is False
    assert result.approved * 5 == result.shown


def test_just_under_one_fifth_is_slow() -> None:
    """Just under 1/5 approved is slow (199 out of 1000)."""
    base = date(2025, 1, 1)
    # 3 days: shown=72, approved=15 -> 216 shown, 45 approved
    # 3 days: shown=72, approved=14 -> 216 shown, 42 approved
    # 8 days: shown=71, approved=14 -> 568 shown, 112 approved
    # Total: 1000 shown, 199 approved
    counts: list[tuple[int, int, int, int]] = []
    for _i in range(3):
        counts.append((72, 15, 57, 0))
    for _i in range(3):
        counts.append((72, 14, 58, 0))
    for _i in range(8):
        counts.append((71, 14, 57, 0))
    days = _make_days(counts, base)
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 1000
    assert result.approved == 199
    assert result.slow is True


def test_missing_day_returns_none() -> None:
    """A missing day in the window returns None (unknown)."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    days = [d for i, d in enumerate(days) if i != 6]
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is None


def test_large_count_near_one_fifth() -> None:
    """Large count near 1/5 where float conversion would round to 0.2.

    19999999998 / 99999999995 rounds to 0.2 in float, but integer
    arithmetic shows 19999999998 * 5 = 99999999990 < 99999999995,
    so it is slow.
    """
    base = date(2025, 1, 1)
    total_shown = 99999999995
    total_approved = 19999999998
    per_day_shown = total_shown // 14
    remainder = total_shown % 14
    per_day_approved = total_approved // 14
    approved_remainder = total_approved % 14

    counts: list[tuple[int, int, int, int]] = []
    for i in range(14):
        s = per_day_shown + (1 if i < remainder else 0)
        a = per_day_approved + (1 if i < approved_remainder else 0)
        counts.append((s, a, s - a, 0))
    days = _make_days(counts, base)
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == total_shown
    assert result.approved == total_approved
    assert result.slow is True


def test_independent_aggregation_reference() -> None:
    """Independent aggregation matches the feedback result for 14 examples."""
    random.seed(42)
    base = date(2025, 1, 1)
    days: list[FeedbackDay] = []
    for i in range(14):
        s = random.randint(1, 50)
        a = random.randint(0, s)
        d = random.randint(0, s - a)
        u = random.randint(0, a)
        days.append(
            FeedbackDay(day=base + timedelta(days=i), shown=s, approved=a, dismissed=d, undone=u)
        )

    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None

    indep_shown = sum(d.shown for d in days)
    indep_approved = sum(d.approved for d in days)
    indep_dismissed = sum(d.dismissed for d in days)
    indep_undone = sum(d.undone for d in days)

    assert result.shown == indep_shown
    assert result.approved == indep_approved
    assert result.dismissed == indep_dismissed
    assert result.undone == indep_undone
    assert result.slow == (indep_shown > 0 and indep_approved * 5 < indep_shown)
