"""Tests for build_counts validation of queue export totals."""

from control_center.backends.build_counts import build_counts


def _make_reported(
    running: float = 0,
    blocked: float = 0,
    review: float = 0,
    pending: float = 0,
    done: float = 0,
    superseded: float = 0,
    cancelled: float = 0,
) -> dict[str, float]:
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
    running: float = 0,
    blocked: float = 0,
    review: float = 0,
    pending: float = 0,
    done: float = 0,
    superseded: float = 0,
    cancelled: float = 0,
) -> dict[str, float]:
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


def test_main_export_case() -> None:
    """908 done, 170 review, 4 running, 105 pending, 20 blocked, 112 superseded, 46 cancelled with 600 visible."""
    reported = _make_reported(
        running=4, blocked=20, review=170, pending=105, done=908, superseded=112, cancelled=46
    )
    shown = _make_shown(
        running=4, blocked=20, review=170, pending=105, done=301, superseded=0, cancelled=0
    )
    result = build_counts(reported, shown)
    assert result is not None
    assert result == {
        "done": 908,
        "review": 170,
        "running": 4,
        "pending": 105,
        "blocked": 20,
    }


def test_export_with_more_than_600_open_and_zero_done_shown() -> None:
    """An export with >600 open tasks and zero done rows shown."""
    reported = _make_reported(
        running=200, blocked=200, review=150, pending=100, done=0, superseded=0, cancelled=0
    )
    shown = _make_shown(
        running=200, blocked=200, review=100, pending=100, done=0, superseded=0, cancelled=0
    )
    result = build_counts(reported, shown)
    assert result is not None
    assert result == {
        "done": 0,
        "review": 150,
        "running": 200,
        "pending": 100,
        "blocked": 200,
    }


def test_export_with_more_than_600_open_obsolete_shown_rejected() -> None:
    """Obsolete shown histogram (200/200/50 pending/150 review) is rejected."""
    reported = _make_reported(
        running=200, blocked=200, review=150, pending=100, done=0, superseded=0, cancelled=0
    )
    shown = _make_shown(
        running=200, blocked=200, review=150, pending=50, done=0, superseded=0, cancelled=0
    )
    assert build_counts(reported, shown) is None


def test_malformed_input_not_mapping() -> None:
    """Malformed input that is not a mapping returns None."""
    assert build_counts("not a mapping", {}) is None
    assert build_counts(None, {}) is None
    assert build_counts(42, {}) is None
    assert build_counts([], {}) is None


def test_negative_counts() -> None:
    """Negative counts in reported or shown return None."""
    reported = _make_reported(running=-1)
    assert build_counts(reported, {}) is None
    shown = _make_shown(blocked=-1)
    assert build_counts(_make_reported(), shown) is None


def test_boolean_values() -> None:
    """Boolean values used as counts return None."""
    reported = _make_reported(running=True)
    assert build_counts(reported, {}) is None
    shown = _make_shown(done=False)
    assert build_counts(_make_reported(), shown) is None


def test_float_values() -> None:
    """Float values used as counts return None."""
    reported = _make_reported(running=1.5)
    assert build_counts(reported, {}) is None
    shown = _make_shown(done=2.0)
    assert build_counts(_make_reported(), shown) is None


def test_huge_values() -> None:
    """Values exceeding 2**31-1 return None."""
    reported = _make_reported(done=2**31)
    assert build_counts(reported, {}) is None
    shown = _make_shown(review=2**31)
    assert build_counts(_make_reported(), shown) is None


def test_hidden_state_names() -> None:
    """Unknown state names in shown return None."""
    reported = _make_reported()
    shown = {"unknown_state": 5}
    assert build_counts(reported, shown) is None
    shown = {"running": 1, "ghost": 2}
    assert build_counts(reported, shown) is None


def test_wrong_row_totals() -> None:
    """Wrong total visible rows return None."""
    reported = _make_reported(running=5, done=5)
    shown = _make_shown(running=3, done=5)
    assert build_counts(reported, shown) is None


def test_visible_deficit_in_higher_priority_state() -> None:
    """Visible deficit in a higher priority state returns None."""
    reported = _make_reported(running=10, blocked=5, review=3, pending=2, done=100)
    shown = _make_shown(running=5, blocked=5, review=3, pending=2, done=105)
    assert build_counts(reported, shown) is None


def test_empty_counts() -> None:
    """Empty reported and shown mappings return valid result."""
    assert build_counts({}, {}) is not None
    assert build_counts({}, {}) == {
        "done": 0,
        "review": 0,
        "running": 0,
        "pending": 0,
        "blocked": 0,
    }


def test_sparse_counts() -> None:
    """Sparse reported and shown with only some keys present."""
    reported = {"running": 3, "done": 7}
    shown = {"running": 3, "done": 7}
    result = build_counts(reported, shown)
    assert result is not None
    assert result == {
        "done": 7,
        "review": 0,
        "running": 3,
        "pending": 0,
        "blocked": 0,
    }


def test_unchanged_input() -> None:
    """The function does not mutate its inputs."""
    reported = _make_reported(running=4, done=10)
    shown = _make_shown(running=4, done=10)
    reported_copy = dict(reported)
    shown_copy = dict(shown)
    build_counts(reported, shown)
    assert reported == reported_copy
    assert shown == shown_copy
