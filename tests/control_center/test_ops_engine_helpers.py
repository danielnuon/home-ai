"""Tests for _local, _last, and _brief helpers in ops/engine.py."""

from datetime import UTC, datetime

import pytest

from control_center.backends.ops.engine import NOT_BUILT, _brief, _last, _local


@pytest.fixture
def now() -> datetime:
    """Return the reference datetime: 2026-12-10 20:00 UTC."""
    return datetime(2026, 12, 10, 20, 0, tzinfo=UTC)


def test_local_none_and_empty(now: datetime) -> None:
    """Test 1: _local(None, now) and _local('', now) give '—'."""
    assert _local(None, now) == "—"
    assert _local("", now) == "—"


def test_local_two_hours_ahead(now: datetime) -> None:
    """Test 2: A stamp 2 hours ahead gives '14:00' (local time)."""
    stamp = "2026-12-10T22:00:00+00:00"
    assert _local(stamp, now) == "14:00"


def test_local_23h59m_and_24h(now: datetime) -> None:
    """Test 3: 23h59m ahead gives HH:MM; 24h ahead gives the day 'Fri Dec 11'."""
    stamp_23h59 = "2026-12-11T19:59:00+00:00"
    assert _local(stamp_23h59, now) == "11:59"
    stamp_24h = "2026-12-11T20:00:00+00:00"
    assert _local(stamp_24h, now) == "Fri Dec 11"


def test_local_past(now: datetime) -> None:
    """Test 4: A stamp in the past gives '12:00' (HH:MM for less than a day)."""
    stamp = "2026-12-09T20:00:00+00:00"
    assert _local(stamp, now) == "12:00"


def test_local_dst_fall_back() -> None:
    """Test 5: DST fall-back: stamp '2026-11-01T09:30:00+00:00' gives '01:30'."""
    now = datetime(2026, 11, 1, 7, 0, tzinfo=UTC)
    stamp = "2026-11-01T09:30:00+00:00"
    assert _local(stamp, now) == "01:30"


def test_last_empty_and_not_built() -> None:
    """Test 6: _last({}) and _last({'built': False}) give NOT_BUILT."""
    assert _last({}) == NOT_BUILT
    assert _last({"built": False}) == NOT_BUILT


def test_last_running() -> None:
    """Test 6: {'built': True, 'running': True} gives status in_progress, label 'running'."""
    result = _last({"built": True, "running": True})
    assert result.status == "in_progress"
    assert result.label == "running"


def test_last_not_run_yet() -> None:
    """Test 6: {'built': True} gives 'not run yet'."""
    result = _last({"built": True})
    assert result.status == "neutral"
    assert result.label == "not run yet"


def test_last_outcomes() -> None:
    """Test 7: Various outcome mappings."""
    # ok with detail "3 files"
    result = _last({"built": True, "last": {"outcome": "ok", "detail": "3 files"}})
    assert result.status == "healthy"
    assert result.label == "ok · 3 files"

    # ok with no detail
    result = _last({"built": True, "last": {"outcome": "ok"}})
    assert result.status == "healthy"
    assert result.label == "ok"

    # failed with "exit 2"
    result = _last({"built": True, "last": {"outcome": "failed", "detail": "exit 2"}})
    assert result.status == "problem"
    assert result.label == "failed: exit 2"

    # skipped with "away mode"
    result = _last({"built": True, "last": {"outcome": "skipped", "detail": "away mode"}})
    assert result.status == "attention"
    assert result.label == "skipped: away mode"

    # unknown outcome
    result = _last({"built": True, "last": {"outcome": "unknown"}})
    assert result.status == "neutral"
    assert result.label == "unknown"


def test_last_not_a_dict() -> None:
    """Test 8: _last with 'last': 'oops' (not a dict) gives 'not run yet'."""
    result = _last({"built": True, "last": "oops"})
    assert result.status == "neutral"
    assert result.label == "not run yet"


def test_brief_valid() -> None:
    """Test 9: _brief with valid data gives expected title, kind, items."""
    data = {
        "id": "daily-2026-12-10",
        "date": "2026-12-10",
        "summary": "2 due",
        "items": ["a"],
    }
    result = _brief(data)
    assert result.title == "Daily brief · Thu Dec 10 06:15"
    assert result.kind == "daily"
    assert result.items == ["a"]


def test_brief_bad_date_and_edge_cases() -> None:
    """Test 10: _brief with bad date, None items, and int items."""
    # bad date
    result = _brief({"date": "bad"})
    assert result.title == "Daily brief"
    assert result.id == "daily-bad"
    assert result.summary == ""
    assert result.items == []

    result = _brief({"date": "2026-12-10", "items": None})
    assert result.items == []

    result = _brief({"date": "2026-12-10", "items": [1, 2]})
    assert result.items == ["1", "2"]


def test_weekly_review_keeps_its_kind_and_title() -> None:
    """A filed weekly review lists as weekly, titled for Sunday 18:00, not as a daily brief."""
    result = _brief({"id": "weekly-2026-12-13", "kind": "weekly", "date": "2026-12-13"})
    assert result.kind == "weekly"
    assert result.title == "Weekly review · Sun Dec 13 18:00"
    assert _brief({"kind": "weekly", "date": "bad"}).title == "Weekly review"
    assert _brief({"kind": "weekly", "date": "2026-12-13"}).id == "weekly-2026-12-13"
    assert _brief({"date": "2026-12-10"}).kind == "daily"
