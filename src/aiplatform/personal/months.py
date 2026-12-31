"""Months as ``YYYY-MM`` text, shared by the finance figures (spec 20.9)."""

import datetime as dt


def month_end(month: str) -> str:
    """The last day of ``month`` (``YYYY-MM``) as ``YYYY-MM-DD``."""
    year, mon = int(month[:4]), int(month[5:7])
    nxt_year, nxt_mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return (dt.date(nxt_year, nxt_mon, 1) - dt.timedelta(days=1)).isoformat()
