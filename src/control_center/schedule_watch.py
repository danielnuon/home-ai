"""Watch for changes in scheduled job execution state."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from control_center.contract.status import ScheduleOverview


def running_jobs(overview: ScheduleOverview) -> frozenset[str]:
    """Return ids of jobs whose last_run.status is 'in_progress'.

    Jobs that are paused but still in progress are included.
    """
    return frozenset(job.id for job in overview.jobs if job.last_run.status == "in_progress")


async def watch_schedule(
    read: Callable[[], ScheduleOverview],
    changed: Callable[[str], object],
    seconds: float = 15.0,
) -> None:
    """Loop forever, calling *read* and notifying when running jobs change.

    Each round calls *read* in a thread via ``asyncio.to_thread`` so that
    socket I/O does not block the server.  When the set of running jobs
    differs from the last successful read, *changed* is called with
    ``"schedule"``.  A read that raises any ``Exception`` is treated as
    no answer: the last set is kept and the loop continues.

    Cancellation ends the loop.
    """
    last_set: frozenset[str] | None = None

    while True:
        try:
            overview = await asyncio.to_thread(read)
        except Exception:  # noqa: BLE001
            # A failed read counts as no answer; keep the last set.
            await asyncio.sleep(seconds)
            continue

        current_set = running_jobs(overview)

        if last_set is not None and current_set != last_set:
            changed("schedule")

        last_set = current_set

        await asyncio.sleep(seconds)
