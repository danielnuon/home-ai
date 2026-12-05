"""Property and oracle tests for obligation recurrence (spec 20.3 and 8.9.6)."""

import calendar
from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.recurrence import Rule, due_soon, next_due

DATES = st.dates(min_value=date(2000, 1, 1), max_value=date(2090, 12, 31))
INTERVALS = st.integers(min_value=1, max_value=14)
MONTH_DAYS = st.one_of(st.none(), st.integers(min_value=1, max_value=31))
GAPS = st.one_of(st.none(), st.integers(min_value=-40, max_value=1200))


def months_between(a: date, b: date) -> int:
    """Whole calendar months from a's month to b's month."""
    return (b.year - a.year) * 12 + b.month - a.month


def occurs_on(rule: Rule, start: date, day: date) -> bool:
    """Brute-force reference: whether ``day`` is an occurrence, judged one day at a time."""
    if day < start:
        return False
    if rule.freq == "DAILY":
        return (day - start).days % rule.interval == 0
    if rule.freq == "WEEKLY":
        return (day - start).days % (7 * rule.interval) == 0
    target = rule.by_month_day or start.day
    last = calendar.monthrange(day.year, day.month)[1]
    if day.day != min(target, last):
        return False
    if rule.freq == "MONTHLY":
        return months_between(start, day) % rule.interval == 0
    return day.month == start.month and (day.year - start.year) % rule.interval == 0


def reference(rule: Rule, start: date, last_done: date | None) -> date:
    """The first occurrence on or after start and after last_done, found by walking days."""
    day = start if last_done is None or last_done < start else last_done + timedelta(days=1)
    while not occurs_on(rule, start, day):
        day += timedelta(days=1)
    return day


def done_after(start: date, gap: int | None) -> date | None:
    """last_done as ``gap`` days after start, or None."""
    return None if gap is None else start + timedelta(days=gap)


@settings(max_examples=200, deadline=None)
@given(DATES, INTERVALS, MONTH_DAYS, GAPS)
def test_monthly_matches_reference(
    start: date, interval: int, month_day: int | None, gap: int | None
) -> None:
    """MONTHLY next_due matches the brute-force reference."""
    rule = Rule("MONTHLY", interval, month_day)
    last_done = done_after(start, gap)
    assert next_due(rule, start, last_done) == reference(rule, start, last_done)


@settings(max_examples=100, deadline=None)
@given(DATES, st.integers(min_value=1, max_value=4), MONTH_DAYS, GAPS)
def test_yearly_matches_reference(
    start: date, interval: int, month_day: int | None, gap: int | None
) -> None:
    """YEARLY next_due matches the brute-force reference."""
    rule = Rule("YEARLY", interval, month_day)
    last_done = done_after(start, gap)
    assert next_due(rule, start, last_done) == reference(rule, start, last_done)


@settings(max_examples=200, deadline=None)
@given(DATES, INTERVALS, GAPS)
def test_daily_matches_reference(start: date, interval: int, gap: int | None) -> None:
    """DAILY next_due matches the brute-force reference."""
    rule = Rule("DAILY", interval)
    last_done = done_after(start, gap)
    assert next_due(rule, start, last_done) == reference(rule, start, last_done)


@settings(max_examples=200, deadline=None)
@given(DATES, INTERVALS, GAPS)
def test_weekly_matches_reference(start: date, interval: int, gap: int | None) -> None:
    """WEEKLY next_due matches the brute-force reference."""
    rule = Rule("WEEKLY", interval)
    last_done = done_after(start, gap)
    assert next_due(rule, start, last_done) == reference(rule, start, last_done)


@settings(max_examples=200, deadline=None)
@given(DATES, INTERVALS, MONTH_DAYS, GAPS)
def test_monthly_calendar_oracle(
    start: date, interval: int, month_day: int | None, gap: int | None
) -> None:
    """MONTHLY result is after start, after last_done, and its day is clamped."""
    rule = Rule("MONTHLY", interval, month_day)
    last_done = done_after(start, gap)
    result = next_due(rule, start, last_done)
    target = rule.by_month_day or start.day
    last_day = calendar.monthrange(result.year, result.month)[1]
    assert result >= start
    if last_done is not None:
        assert result > last_done
    assert result.day == min(target, last_day)


@settings(max_examples=200, deadline=None)
@given(DATES, st.integers(min_value=0, max_value=60), DATES)
def test_due_soon_property(due: date, lead: int, today: date) -> None:
    """due_soon equals (due - today).days <= lead."""
    assert due_soon(due, lead, today) == ((due - today).days <= lead)


def test_d1_monthly_edge_cases() -> None:
    """D1: MONTHLY edge cases with month-end dates."""
    rule = Rule("MONTHLY")
    assert next_due(rule, date(2026, 11, 30), date(2026, 11, 30)) == date(2026, 12, 30)
    rule31 = Rule("MONTHLY", 1, 31)
    assert next_due(rule31, date(2026, 11, 1), date(2026, 11, 30)) == date(2026, 12, 31)
    assert next_due(rule, date(2026, 12, 31), date(2026, 12, 31)) == date(2027, 1, 31)


def test_d2_monthly_day_drift() -> None:
    """D2: MONTHLY from Jan 31 does not drift to 28."""
    rule = Rule("MONTHLY")
    assert next_due(rule, date(2027, 1, 31), date(2027, 1, 31)) == date(2027, 2, 28)
    assert next_due(rule, date(2027, 1, 31), date(2027, 2, 28)) == date(2027, 3, 31)


def test_d3_d4_yearly_edge_cases() -> None:
    """D3/D4: YEARLY leap-year edge cases."""
    rule = Rule("YEARLY")
    assert next_due(rule, date(2028, 2, 29), date(2028, 2, 29)) == date(2029, 2, 28)
    assert next_due(rule, date(2028, 2, 29), date(2031, 3, 1)) == date(2032, 2, 29)
    assert next_due(rule, date(2028, 2, 29), date(2099, 3, 1)) == date(2100, 2, 28)


def test_d1_with_interval() -> None:
    """D1 with intervals: MONTHLY interval 5."""
    rule = Rule("MONTHLY", 5)
    assert next_due(rule, date(2026, 10, 15), date(2026, 10, 15)) == date(2027, 3, 15)


def test_d12_due_soon_edge_cases() -> None:
    """D12: due_soon exact boundary values."""
    assert due_soon(date(2026, 12, 12), 7, date(2026, 12, 5)) is True
    assert due_soon(date(2026, 12, 13), 7, date(2026, 12, 5)) is False
