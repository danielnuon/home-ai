"""Watch for changes in hardware timestamp readings."""

from __future__ import annotations

import asyncio
from collections.abc import Callable


async def watch_hardware(
    read: Callable[[], str | None],
    changed: Callable[[str], object],
    seconds: float = 10.0,
) -> None:
    """Loop forever, calling *read* and notifying when the stamp changes.

    Each round calls *read* in a thread via ``asyncio.to_thread`` so that
    blocking I/O does not block the event loop.  When the reading differs
    from the last known value, *changed* is called with ``"system"``.
    A read that raises any ``Exception`` is treated as no answer (``None``).

    Cancellation ends the loop.
    """
    last_stamp: str | None = None
    first = True

    while True:
        try:
            stamp = await asyncio.to_thread(read)
        except Exception:  # noqa: BLE001
            stamp = None

        if not first and stamp != last_stamp:
            changed("system")

        last_stamp = stamp
        first = False

        await asyncio.sleep(seconds)
