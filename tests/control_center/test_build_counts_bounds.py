"""Tests for build_counts validation of queue totals bounds and state limits."""

from control_center.backends.build_counts import build_counts


def _make_reported(
    running: int = 0,
    blocked: int = 0,
    review: int = 0,
    pending: int = 0,
    done: int = 0,
    superseded: int = 0,
    cancelled: int = 0,
) -> dict[str, int]:
    """Return a full reported dict with the given state counts."""
    return {
        "running": running,
        "blocked": blocked,
        "review": review,
        "pending": pending,
        "done": done,
        "superseded": superseded,
        "cancelled": cancelled,
    }


def _make_shown(
    running: int = 0,
    blocked: int = 0,
    review: int = 0,
    pending: int = 0,
    done: int = 0,
    superseded: int = 0,
    cancelled: int = 0,
) -> dict[str, int]:
    """Return a full shown dict with the given state counts."""
    return {
        "running": running,
        "blocked": blocked,
        "review": review,
        "pending": pending,
        "done": done,
        "superseded": superseded,
        "cancelled": cancelled,
    }


def test_unknown_key_in_reported() -> None:
    """Unknown key in reported returns None."""
    assert build_counts({"unknown": 5}, {}) is None


def test_valid_done_with_zero_shown() -> None:
    """Valid done count with matching shown rows is accepted."""
    reported = _make_reported(done=100)
    shown = _make_shown(done=100)
    result = build_counts(reported, shown)
    assert result is not None
    assert result["done"] == 100


def test_unknown_key_in_shown() -> None:
    """Unknown key in shown returns None."""
    reported = _make_reported()
    shown = {"unknown": 5}
    assert build_counts(reported, shown) is None


def test_valid_done_plus_unknown_key_rejected() -> None:
    """Valid done with an unknown key in shown is rejected."""
    reported = _make_reported(done=100)
    shown = {"done": 100, "unknown": 0}
    assert build_counts(reported, shown) is None


def test_900_done_with_600_visible_cancelled() -> None:
    """900 done with 600 visible cancelled is valid."""
    reported = _make_reported(done=900, cancelled=600)
    shown = _make_shown(done=300, cancelled=300)
    result = build_counts(reported, shown)
    assert result is not None
    assert result["done"] == 900


def test_600_superseded_with_599_visible_superseded_and_one_done() -> None:
    """600 superseded with 599 visible superseded and one done is valid."""
    reported = _make_reported(superseded=600, done=1)
    shown = _make_shown(superseded=599, done=1)
    result = build_counts(reported, shown)
    assert result is not None
    assert result["done"] == 1


def test_missing_shown_defaults_to_zero() -> None:
    """Sparse shown with missing keys defaults to zero."""
    reported = _make_reported(done=100)
    shown = {"done": 100}
    result = build_counts(reported, shown)
    assert result is not None
    assert result["done"] == 100


def test_wrong_top_level_types() -> None:
    """Wrong top-level types for reported or shown return None."""
    assert build_counts([], {}) is None
    assert build_counts({}, []) is None
    assert build_counts(42, {}) is None
    assert build_counts({}, 42) is None
    assert build_counts(None, {}) is None
    assert build_counts({}, None) is None


def test_max_reported_done_accepted() -> None:
    """Reported done=2**31-1 with shown done=600 is accepted."""
    reported = _make_reported(done=2**31 - 1)
    shown = _make_shown(done=600)
    result = build_counts(reported, shown)
    assert result is not None
    assert result["done"] == 2**31 - 1


def test_next_number_over_max_rejected() -> None:
    """Reported done=2**31 is rejected (over max)."""
    reported = _make_reported(done=2**31)
    shown = _make_shown(done=600)
    assert build_counts(reported, shown) is None


def test_pending_501_review_100_done_1_visible_invalid() -> None:
    """pending=501 and review=100 and done=1 with 100/499/1 visible is invalid."""
    reported = _make_reported(pending=501, review=100, done=1)
    shown = _make_shown(review=100, pending=499, done=1)
    assert build_counts(reported, shown) is None


def test_pending_501_review_100_done_1_visible_valid() -> None:
    """pending=501 and review=100 and done=1 with 501/99/0 visible is valid."""
    reported = _make_reported(pending=501, review=100, done=1)
    shown = _make_shown(pending=501, review=99, done=0)
    result = build_counts(reported, shown)
    assert result is not None
    assert result["pending"] == 501


def test_pending_501_review_100_obsolete_shown_rejected() -> None:
    """Obsolete shown (500 pending, 100 review) is rejected with same reported totals."""
    reported = _make_reported(pending=501, review=100, done=1)
    shown = _make_shown(pending=500, review=100, done=0)
    assert build_counts(reported, shown) is None


def test_reported_review_600_done_1_accepted() -> None:
    """A 600-review window with 1 done is accepted."""
    reported = _make_reported(review=600, done=1)
    shown = _make_shown(review=600, done=0)
    result = build_counts(reported, shown)
    assert result is not None
    assert result["review"] == 600
    wrong = _make_shown(review=599, done=1)
    assert build_counts(reported, wrong) is None


def test_reported_review_599_done_1_returns_none() -> None:
    """A 599-review and 1-done window returns None."""
    reported = _make_reported(review=599, done=1)
    shown = _make_shown(review=599, done=0)
    assert build_counts(reported, shown) is None
