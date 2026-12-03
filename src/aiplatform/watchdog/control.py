"""Starting, stopping and inspecting services through launchd (spec 5.4, 12.4).

The watchdog's actions are a fixed list in code (spec 12.4). Phase 1 needs three of them: read a
service's state, restart it, and stop it for good. The rest (degraded modes, job classes, lanes,
alerts through the gate, the heartbeat) arrive with the phases that build what they act on.
"""

import re
import subprocess
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ServiceState:
    """What launchd reports about a loaded service."""

    running: bool
    pid: int | None
    runs: int
    """How many times launchd has started it since it was loaded; a rise means restarts."""


class ServiceControl(Protocol):
    """The watchdog's fixed actions on a service."""

    def state(self, label: str) -> ServiceState | None:
        """The service's state, or None when it is not loaded."""
        ...

    def restart(self, label: str) -> None:
        """Kill and start the service."""
        ...

    def stop(self, label: str) -> None:
        """Stop the service and keep it stopped, across reboots too, until the Owner clears it."""
        ...


LAUNCHCTL = "/bin/launchctl"
_FIELD = re.compile(r"^\s*(state|pid|runs) = (\S+)\s*$", re.MULTILINE)


def parse_print(text: str) -> ServiceState:
    """Read the state, pid and run count from ``launchctl print`` [CHECK the format on macOS 27]."""
    fields = dict(_FIELD.findall(text))
    pid = fields.get("pid")
    return ServiceState(
        running=fields.get("state") == "running",
        pid=int(pid) if pid and pid.isdigit() else None,
        runs=int(fields.get("runs", "0")),
    )


class LaunchctlControl:
    """Acts on LaunchDaemons in the ``system`` domain."""

    def __init__(self, domain: str = "system") -> None:
        """Act on services in ``domain``."""
        self.domain = domain

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [LAUNCHCTL, *args], capture_output=True, text=True, check=False, timeout=30
        )

    def state(self, label: str) -> ServiceState | None:
        """Parse ``launchctl print system/<label>``."""
        result = self._run("print", f"{self.domain}/{label}")
        return parse_print(result.stdout) if result.returncode == 0 else None

    def restart(self, label: str) -> None:
        """Enable and bootstrap the service (harmless when already so), then kickstart it.

        So a service the breaker stopped comes back too.
        """
        self._run("enable", f"{self.domain}/{label}")
        self._run("bootstrap", self.domain, f"/Library/LaunchDaemons/{label}.plist")
        self._run("kickstart", "-k", f"{self.domain}/{label}")

    def stop(self, label: str) -> None:
        """``launchctl disable`` (survives reboots), then ``bootout``.

        Clearing it is the Owner's: ``launchctl enable system/<label>`` and ``launchctl bootstrap
        system /Library/LaunchDaemons/<label>.plist``; from Phase 4, a gate-signed
        ``restart_service`` record, which `restart` carries out.
        """
        self._run("disable", f"{self.domain}/{label}")
        self._run("bootout", f"{self.domain}/{label}")
