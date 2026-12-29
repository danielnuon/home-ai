"""Offline tests for suggestion_feedback.feedback (spec v2 section 15.6)."""

from datetime import date, datetime, timedelta

from aiplatform.jobs.suggestion_feedback import FeedbackDay, feedback


def _make_days(counts: list[tuple[int, int, int, int]], base: date) -> list[FeedbackDay]:
    """Build FeedbackDay list from (shown, approved, dismissed, undone) tuples."""
    return [
        FeedbackDay(day=base + timedelta(days=i), shown=s, approved=a, dismissed=d, undone=u)
        for i, (s, a, d, u) in enumerate(counts)
    ]


def test_one_in_five_not_slow() -> None:
    """Exactly 1/5 approved is not slow."""
    days = _make_days(
        [(100, 20, 80, 0)] * 14,
        date(2025, 1, 1),
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.slow is False
    assert result.shown == 1400
    assert result.approved == 280


def test_slow_feedback() -> None:
    """Fewer than 1/5 approved is slow."""
    days = _make_days(
        [(100, 10, 90, 0)] * 14,
        date(2025, 1, 1),
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.slow is True
    assert result.shown == 1400
    assert result.approved == 140


def test_zero_shown_not_slow() -> None:
    """Zero shown is not slow (shown > 0 is required)."""
    days = _make_days(
        [(0, 0, 0, 0)] * 14,
        date(2025, 1, 1),
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.slow is False
    assert result.shown == 0


def test_new_year_sum_shuffled_generator() -> None:
    """Sum across New Year with shuffled generator input."""
    base = date(2025, 1, 8)
    days = [
        FeedbackDay(day=base + timedelta(days=i), shown=10, approved=2, dismissed=8, undone=0)
        for i in range(14)
    ]

    def shuffled() -> FeedbackDay:
        yield from reversed(days)

    result = feedback(shuffled(), date(2025, 1, 22))
    assert result is not None
    assert result.shown == 140
    assert result.approved == 28
    assert result.dismissed == 112
    assert result.undone == 0


def test_no_double_counting() -> None:
    """Duplicate dates in the window return None."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [FeedbackDay(day=base, shown=5, approved=1, dismissed=4, undone=0)]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_skipped_current_day() -> None:
    """Today's date is not included in the window."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 14,
        base,
    )
    # All 14 required days are present; today's extra day is skipped
    today_extra = FeedbackDay(day=date(2025, 1, 15), shown=100, approved=10, dismissed=90, undone=0)
    days.append(today_extra)
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 140


def test_missing_day_returns_none() -> None:
    """Missing a required date returns None."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_impossible_count_pairs() -> None:
    """approved + dismissed > shown returns None."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [
        FeedbackDay(day=base + timedelta(days=13), shown=10, approved=6, dismissed=5, undone=0)
    ]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_undone_gt_approved_returns_none() -> None:
    """undone > approved returns None."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [
        FeedbackDay(day=base + timedelta(days=13), shown=10, approved=1, dismissed=9, undone=2)
    ]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_bool_count_returns_none() -> None:
    """Boolean counts are rejected."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [
        FeedbackDay(day=base + timedelta(days=13), shown=True, approved=1, dismissed=9, undone=0)
    ]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_noninteger_count_returns_none() -> None:
    """Non-integer counts are rejected."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [
        FeedbackDay(day=base + timedelta(days=13), shown=10.5, approved=1, dismissed=9, undone=0)
    ]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_datetime_invalid() -> None:
    """datetime objects are rejected as dates."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [FeedbackDay(day=datetime(2025, 1, 14), shown=10, approved=1, dismissed=9, undone=0)]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_date_min_invalid() -> None:
    """date.min as a day entry returns None."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [FeedbackDay(day=date.min, shown=10, approved=1, dismissed=9, undone=0)]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_negative_count_returns_none() -> None:
    """Negative counts are rejected."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(10, 2, 8, 0)] * 13,
        base,
    )
    extra = [
        FeedbackDay(day=base + timedelta(days=13), shown=10, approved=-1, dismissed=9, undone=0)
    ]
    days.extend(extra)
    assert feedback(iter(days), date(2025, 1, 15)) is None


def test_large_synthetic_value() -> None:
    """True integer arithmetic with a large synthetic value."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(1_000_000, 100_000, 900_000, 50_000)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.shown == 14_000_000
    assert result.approved == 1_400_000
    assert result.dismissed == 12_600_000
    assert result.undone == 700_000
    assert result.slow is True  # 1.4M * 5 = 7M < 14M


def test_undone_stays_in_own_field() -> None:
    """Undo stays in its own field and never cancels an approval."""
    base = date(2025, 1, 1)
    days = _make_days(
        [(100, 10, 80, 5)] * 14,
        base,
    )
    result = feedback(iter(days), date(2025, 1, 15))
    assert result is not None
    assert result.approved == 140
    assert result.undone == 70
    assert result.dismissed == 1120


def test_empty_iterable_returns_none() -> None:
    """Empty iterable returns None (missing days)."""
    assert feedback(iter([]), date(2025, 1, 15)) is None


def test_invalid_today_returns_none() -> None:
    """Invalid today returns None."""
    days = _make_days(
        [(10, 2, 8, 0)] * 14,
        date(2025, 1, 1),
    )
    assert feedback(iter(days), datetime(2025, 1, 15)) is None
    assert feedback(iter(days), "not-a-date") is None
