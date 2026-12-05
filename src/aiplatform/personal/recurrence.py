"""Compute when a date-based obligation is next due (spec 20.3).

Parses a small subset of iCalendar RRULE and computes the next occurrence
date for daily, weekly, monthly, and yearly recurrence patterns.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta


class RuleError(ValueError):
    """A rule this module cannot read."""


@dataclass(frozen=True)
class Rule:
    """A parsed recurrence rule.

    Attributes:
        freq: One of 'DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY'.
        interval: The interval between occurrences (>= 1).
        by_month_day: The day of month to recur on (1-31), only for MONTHLY/YEARLY; YEARLY
            uses it in the start date's month.
    """

    freq: str
    interval: int = 1
    by_month_day: int | None = None


def _safe_day(year: int, month: int, day: int) -> int:
    """Return the day clamped to the last day of the month if needed."""
    return min(day, calendar.monthrange(year, month)[1])


def _parse_parts(text: str) -> dict[str, str]:
    """Split RRULE text into a dict of uppercase key-value pairs."""
    parts: dict[str, str] = {}
    for raw in text.split(";"):
        part = raw.strip()
        if not part:
            continue
        if "=" not in part:
            raise RuleError(f"invalid part: {part}")
        key, value = part.split("=", 1)
        key_upper = key.upper()
        if key_upper in parts:
            raise RuleError(f"duplicate part: {key_upper}")
        parts[key_upper] = value
    return parts


def _validate_freq(parts: dict[str, str]) -> str:
    """Validate and return the FREQ value."""
    if "FREQ" not in parts:
        raise RuleError("no FREQ")
    freq = parts["FREQ"].upper()
    valid_freqs = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
    if freq not in valid_freqs:
        raise RuleError(f"FREQ must be one of {sorted(valid_freqs)}, got {freq}")
    return freq


def _validate_interval(parts: dict[str, str]) -> int:
    """Validate and return the INTERVAL value."""
    if "INTERVAL" not in parts:
        return 1
    try:
        interval = int(parts["INTERVAL"])
    except ValueError as err:
        raise RuleError(f"INTERVAL not a whole number: {parts['INTERVAL']}") from err
    if interval < 1:
        raise RuleError(f"INTERVAL must be at least 1, got {interval}")
    return interval


def _validate_by_month_day(parts: dict[str, str], freq: str) -> int | None:
    """Validate and return the BYMONTHDAY value if present."""
    if "BYMONTHDAY" not in parts:
        return None
    try:
        by_month_day = int(parts["BYMONTHDAY"])
    except ValueError as err:
        raise RuleError(f"BYMONTHDAY not a number: {parts['BYMONTHDAY']}") from err
    if by_month_day < 1 or by_month_day > 31:
        raise RuleError(f"BYMONTHDAY must be 1 to 31, got {by_month_day}")
    if freq not in ("MONTHLY", "YEARLY"):
        raise RuleError(f"BYMONTHDAY only valid with MONTHLY or YEARLY, got {freq}")
    return by_month_day


def _validate_no_extra(parts: dict[str, str]) -> None:
    """Raise if any unsupported part names are present."""
    allowed = {"FREQ", "INTERVAL", "BYMONTHDAY"}
    for key in parts:
        if key not in allowed:
            raise RuleError(f"unsupported part: {key}")


def parse(text: str) -> Rule:
    """Parse an RRULE text string into a Rule; raises `RuleError` for a rule it cannot read.

    Args:
        text: A string like 'RRULE:FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=15'.

    Returns:
        A Rule instance parsed from the text.
    """
    text = text.strip()
    if text.upper().startswith("RRULE:"):
        text = text[6:]

    parts = _parse_parts(text)
    freq = _validate_freq(parts)
    interval = _validate_interval(parts)
    by_month_day = _validate_by_month_day(parts, freq)
    _validate_no_extra(parts)

    return Rule(freq=freq, interval=interval, by_month_day=by_month_day)


def _candidate(rule: Rule, start: date, k: int) -> date:
    """Compute the k-th candidate date for the rule starting from start."""
    if rule.freq == "DAILY":
        return start + timedelta(days=k * rule.interval)
    if rule.freq == "WEEKLY":
        return start + timedelta(days=k * rule.interval * 7)
    target_day = rule.by_month_day if rule.by_month_day is not None else start.day
    if rule.freq == "MONTHLY":
        months = start.month - 1 + k * rule.interval
        year, month = start.year + months // 12, months % 12 + 1
        return date(year, month, _safe_day(year, month, target_day))
    if rule.freq == "YEARLY":
        year = start.year + k * rule.interval
        return date(year, start.month, _safe_day(year, start.month, target_day))
    raise RuleError(f"unknown freq: {rule.freq}")


def next_due(rule: Rule, start: date, last_done: date | None = None) -> date:
    """Compute the next due date for a recurrence rule.

    The first occurrence strictly after last_done, or the first on or after
    start when last_done is None.

    Args:
        rule: The recurrence rule.
        start: The start date of the recurrence.
        last_done: The last date the obligation was fulfilled.

    Returns:
        The next due date.
    """
    k = 0
    if last_done is not None and rule.freq in ("DAILY", "WEEKLY"):
        step = rule.interval * (7 if rule.freq == "WEEKLY" else 1)
        k = max((last_done - start).days // step + 1, 0)
    while True:
        candidate = _candidate(rule, start, k)
        if candidate >= start and (last_done is None or candidate > last_done):
            return candidate
        k += 1


def due_soon(next_due_date: date, lead_days: int, today: date) -> bool:
    """Check if an obligation is due soon.

    True when today >= next_due - timedelta(days=lead_days).

    Args:
        next_due_date: The next due date of the obligation.
        lead_days: The number of days before the due date to consider 'soon'.
        today: The current date.

    Returns:
        True if the obligation is due soon.
    """
    return today >= next_due_date - timedelta(days=lead_days)
