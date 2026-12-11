"""Quiet hours for approval cards (spec 11.8; decision 246).

The gate reads its own ``quiet_hours`` setting, written ``HH:MM–HH:MM`` (an en dash, or a plain
hyphen) in the Mac's local time. A card raised inside the window is held: front ends deliver it
at the window's end, and its expiry starts then, so a night request never expires unseen. An
unreadable value holds nothing (the card is delivered at once, the usual behaviour), and the
problem is the settings store's to refuse.

Not here: the "Owner wrote in the last 10 minutes" exception, which only the front ends know;
they may deliver a held card early, and the longer expiry still stands.
"""

import re
from datetime import datetime, time, timedelta, tzinfo

WINDOW = re.compile(r"([01]\d|2[0-3]):([0-5]\d)\s*[–-]\s*([01]\d|2[0-3]):([0-5]\d)")
"""``22:00–06:00``: start and end, each ``HH:MM`` on a 24-hour clock."""


def parse_window(value: object) -> tuple[time, time] | None:
    """The window's start and end, or None for an unreadable or empty (start equals end) value.

    Args:
        value: The setting's value.

    Returns:
        ``(start, end)`` or None.
    """
    if not isinstance(value, str):
        return None
    match = WINDOW.fullmatch(value.strip())
    if match is None:
        return None
    start = time(int(match[1]), int(match[2]))
    end = time(int(match[3]), int(match[4]))
    return None if start == end else (start, end)


def held_until(now: float, value: object, tz: tzinfo | None = None) -> float | None:
    """When a card raised at ``now`` is delivered, or None outside quiet hours.

    The window may cross midnight (22:00–06:00) or not (01:00–05:00). The start is inside the
    window and the end is not.

    Args:
        now: Seconds since the epoch.
        value: The ``quiet_hours`` setting.
        tz: The Mac's time zone; None uses the system's.

    Returns:
        The epoch seconds of the window's next end, or None.
    """
    window = parse_window(value)
    if window is None:
        return None
    start, end = window
    local = datetime.fromtimestamp(now, tz)  # naive local time when tz is None
    clock = local.time().replace(tzinfo=None)
    crosses = start > end
    inside = (clock >= start or clock < end) if crosses else start <= clock < end
    if not inside:
        return None
    day = local.date() + timedelta(days=1) if crosses and clock >= start else local.date()
    release = datetime.combine(day, end)
    return (release.replace(tzinfo=tz) if tz else release).timestamp()
