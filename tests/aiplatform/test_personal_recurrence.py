"""Tests for recurrence module (spec 20.3)."""

from datetime import date, timedelta

import pytest

from aiplatform.personal.recurrence import (
    Rule,
    RuleError,
    due_soon,
    next_due,
    parse,
)


class TestParse:
    """Tests for the parse function."""

    def test_rrule_prefix(self) -> None:
        """Parse of 'RRULE:freq=monthly;interval=3;bymonthday=15' gives Rule('MONTHLY', 3, 15)."""
        result = parse("RRULE:freq=monthly;interval=3;bymonthday=15")
        assert result == Rule("MONTHLY", 3, 15)

    @pytest.mark.parametrize(
        "text,error_contains",
        [
            ("", "no FREQ"),
            ("FREQ=HOURLY", "FREQ must be one of"),
            ("FREQ=DAILY;INTERVAL=0", "INTERVAL must be at least 1"),
            ("FREQ=DAILY;INTERVAL=abc", "INTERVAL not a whole number"),
            ("FREQ=DAILY;INTERVAL=-1", "INTERVAL must be at least 1"),
            ("FREQ=MONTHLY;BYMONTHDAY=0", "BYMONTHDAY must be 1 to 31"),
            ("FREQ=MONTHLY;BYMONTHDAY=32", "BYMONTHDAY must be 1 to 31"),
            ("FREQ=DAILY;BYMONTHDAY=15", "BYMONTHDAY only valid with MONTHLY or YEARLY"),
            ("FREQ=MONTHLY;BYDAY=MO", "unsupported part: BYDAY"),
            ("FREQ=MONTHLY;COUNT=10", "unsupported part: COUNT"),
            ("FREQ=MONTHLY;UNTIL=20261231", "unsupported part: UNTIL"),
        ],
    )
    def test_parse_errors(self, text: str, error_contains: str) -> None:
        """Each RuleError case raises RuleError with the expected message."""
        with pytest.raises(RuleError, match=error_contains):
            parse(text)


class TestNextDue:
    """Tests for the next_due function."""

    def test_daily_interval_2_with_last_done(self) -> None:
        """DAILY interval 2 from 2026-01-01 with last_done 2026-01-04 gives 2026-01-05."""
        rule = Rule("DAILY", 2)
        result = next_due(rule, date(2026, 1, 1), date(2026, 1, 4))
        assert result == date(2026, 1, 5)

    def test_weekly_last_done_none(self) -> None:
        """WEEKLY from 2026-01-01 with last_done None gives 2026-01-01."""
        rule = Rule("WEEKLY")
        result = next_due(rule, date(2026, 1, 1))
        assert result == date(2026, 1, 1)

    def test_weekly_last_done_same(self) -> None:
        """WEEKLY from 2026-01-01 with last_done 2026-01-01 gives 2026-01-08."""
        rule = Rule("WEEKLY")
        result = next_due(rule, date(2026, 1, 1), date(2026, 1, 1))
        assert result == date(2026, 1, 8)

    def test_weekly_interval_1_far_last_done(self) -> None:
        """WEEKLY interval 1 with last_done 2027-01-01 gives 2027-01-07, 53 weeks on."""
        start = date(2026, 1, 1)
        result = next_due(Rule("WEEKLY"), start, date(2027, 1, 1))
        assert result == start + timedelta(weeks=53)

    def test_last_done_before_start_gives_start(self) -> None:
        """A last_done before the start never yields a date before the start."""
        assert next_due(Rule("DAILY"), date(2026, 3, 1), date(2026, 1, 1)) == date(2026, 3, 1)

    def test_monthly_last_done_none(self) -> None:
        """MONTHLY from 2026-01-31: last_done None gives 2026-01-31."""
        rule = Rule("MONTHLY")
        result = next_due(rule, date(2026, 1, 31))
        assert result == date(2026, 1, 31)

    def test_monthly_last_done_same(self) -> None:
        """MONTHLY from 2026-01-31: last_done 2026-01-31 gives 2026-02-28."""
        rule = Rule("MONTHLY")
        result = next_due(rule, date(2026, 1, 31), date(2026, 1, 31))
        assert result == date(2026, 2, 28)

    def test_monthly_feb_to_mar(self) -> None:
        """MONTHLY from 2026-01-31: last_done 2026-02-28 gives 2026-03-31."""
        rule = Rule("MONTHLY")
        result = next_due(rule, date(2026, 1, 31), date(2026, 2, 28))
        assert result == date(2026, 3, 31)

    @pytest.mark.parametrize(
        ("rule", "start", "last_done", "expected"),
        [
            (Rule("MONTHLY"), date(2026, 1, 31), date(2026, 11, 30), date(2026, 12, 31)),
            (Rule("MONTHLY", by_month_day=31), date(2026, 12, 1), None, date(2026, 12, 31)),
            (Rule("YEARLY"), date(2025, 12, 31), date(2025, 12, 31), date(2026, 12, 31)),
            (Rule("MONTHLY"), date(2026, 11, 30), date(2026, 12, 30), date(2027, 1, 30)),
        ],
    )
    def test_december_and_year_end(
        self, rule: Rule, start: date, last_done: date | None, expected: date
    ) -> None:
        """December keeps its 31 days and the year rolls over (review finding on C1c)."""
        assert next_due(rule, start, last_done) == expected

    def test_monthly_by_month_day(self) -> None:
        """MONTHLY with by_month_day=15 from 2026-01-20 gives 2026-02-15 when last_done is None."""
        rule = Rule("MONTHLY", by_month_day=15)
        result = next_due(rule, date(2026, 1, 20))
        assert result == date(2026, 2, 15)

    def test_monthly_interval_3(self) -> None:
        """MONTHLY interval 3 from 2026-01-10 with last_done 2026-01-10 gives 2026-04-10."""
        rule = Rule("MONTHLY", interval=3)
        result = next_due(rule, date(2026, 1, 10), date(2026, 1, 10))
        assert result == date(2026, 4, 10)

    def test_yearly_leap_fallback(self) -> None:
        """YEARLY from 2024-02-29 with last_done 2024-02-29 gives 2025-02-28."""
        rule = Rule("YEARLY")
        result = next_due(rule, date(2024, 2, 29), date(2024, 2, 29))
        assert result == date(2025, 2, 28)


class TestDueSoon:
    """Tests for the due_soon function."""

    def test_due_soon_true_on_lead_day(self) -> None:
        """due_soon true on the day the lead time starts."""
        next_due_date = date(2026, 1, 10)
        today = next_due_date - timedelta(days=3)
        assert due_soon(next_due_date, 3, today) is True

    def test_due_soon_false_day_before(self) -> None:
        """due_soon false the day before."""
        next_due_date = date(2026, 1, 10)
        today = next_due_date - timedelta(days=4)
        assert due_soon(next_due_date, 3, today) is False
