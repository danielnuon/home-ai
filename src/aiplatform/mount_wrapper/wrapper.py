"""Waiting for the volume and handing over to the service (spec 5.5)."""

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from aiplatform.audit_logger.client import AuditSink

TIMEOUT_S = 120.0


@dataclass
class Waiter:
    """Polls for a mounted volume; tests swap the clock, sleep and mount check."""

    volume: Path
    audit: AuditSink
    service: str
    is_mounted: Callable[[Path], bool] = os.path.ismount
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    poll_s: float = 1.0
    degraded: bool = field(default=False, init=False)

    def wait_until(self, deadline: float | None) -> bool:
        """Poll until the volume is mounted (True) or the deadline passes (False)."""
        while not self.is_mounted(self.volume):
            if deadline is not None and self.clock() >= deadline:
                return False
            self.sleep(self.poll_s)
        return True

    def wait(self, timeout_s: float = TIMEOUT_S) -> None:
        """Return once the volume is mounted, recording the degraded mode if that takes long."""
        if self.wait_until(self.clock() + timeout_s):
            return
        self.degraded = True
        self._emit("enter")
        self.wait_until(None)
        self._emit("clear")

    def _emit(self, action: str) -> None:
        self.audit.emit(
            {
                "event": "degraded_mode",
                "component": "mount-wrapper",
                "target": "drive_missing",
                "result": action,
                "detail": {"service": self.service, "volume": str(self.volume)},
            }
        )


def run(waiter: Waiter, command: list[str], timeout_s: float = TIMEOUT_S) -> None:
    """Wait for the volume, then replace this process with the service."""
    waiter.wait(timeout_s)
    os.execvp(command[0], command)
