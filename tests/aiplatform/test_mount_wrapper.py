"""Mount wrapper: wait for the drive, degrade instead of crash-looping (spec 5.5)."""

from pathlib import Path

from aiplatform.mount_wrapper.wrapper import Waiter
from tests.aiplatform.conftest import RecordingAudit


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_a_drive_already_there_starts_the_service_at_once(audit: RecordingAudit) -> None:
    """5.5: no wait and no degraded mode when the volume is mounted."""
    clock = _Clock()
    waiter = Waiter(
        Path("/Volumes/Data"), audit, "tool-server", lambda _p: True, clock, clock.sleep
    )

    waiter.wait()

    assert (clock.now, waiter.degraded, audit.events) == (0.0, False, [])


def test_a_missing_drive_degrades_after_120_seconds_then_recovers(
    audit: RecordingAudit,
) -> None:
    """5.5: the wrapper waits 120 s, records degraded mode, keeps waiting, and clears it."""
    clock = _Clock()
    mounted_at = 600.0  # the Resilience suite mounts the drive 10 minutes late

    def is_mounted(_path: Path) -> bool:
        return clock.now >= mounted_at

    waiter = Waiter(Path("/Volumes/Data"), audit, "tool-server", is_mounted, clock, clock.sleep)
    waiter.wait()

    assert waiter.degraded
    assert clock.now == mounted_at
    assert [e["result"] for e in audit.events] == ["enter", "clear"]
    assert audit.events[0]["target"] == "drive_missing"
