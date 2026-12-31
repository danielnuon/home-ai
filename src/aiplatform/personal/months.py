"""Months as ``YYYY-MM`` text, shared by the finance figures (spec 20.9)."""

import datetime as dt


def month_end(month: str) -> str:
    """The last day of ``month`` (``YYYY-MM``) as ``YYYY-MM-DD``."""
    year, mon = int(month[:4]), int(month[5:7])
    nxt_year, nxt_mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return (dt.date(nxt_year, nxt_mon, 1) - dt.timedelta(days=1)).isoformat()


def months_ending(month: str, count: int) -> tuple[str, ...]:
    """The ``count`` months ending with ``month`` (``YYYY-MM``), oldest first.

    Args:
        month: The last month.
        count: How many, at least 1.

    Returns:
        ``YYYY-MM`` strings; ``months_ending("2026-02", 3)`` is 2025-12, 2026-01, 2026-02.
    """
    year_str, m_str = month.split("-")
    year, m = int(year_str), int(m_str)
    result: list[str] = []
    for i in range(count):
        m2 = m - i
        y2 = year
        while m2 <= 0:
            m2 += 12
            y2 -= 1
        result.append(f"{y2:04d}-{m2:02d}")
    result.reverse()
    return tuple(result)
