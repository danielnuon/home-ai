"""Mock platform updates for development, tests and the preview (decision 225).

With mock data one update is waiting, so the Updates page and its banner can be seen and used:
Install asks the virtual authenticator, then the install "runs", a step every few seconds with
its progress (decision 228), and ends installed. With live
data (the installed Brain without the real gate) nothing is waiting.
"""

import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime

from aiplatform.release.impact import DESK_ACCOUNT, DESK_COMMAND, DESK_RECOVERY
from control_center.backends.errors import NotFoundError, StepUpRequiredError
from control_center.backends.gate.releases import install_progress, phase_names
from control_center.backends.mock.gate_step_up import MOCK_ASSERTION_PREFIX
from control_center.contract.release import (
    AvailableUpdate,
    InstallStatus,
    ReleaseVersion,
    UpdateChallenge,
    UpdateChange,
    UpdatesOverview,
)
from control_center.events import EventBus

INSTALLED = "9d5d6cd1" + "0" * 32
WAITING = "4f2a7be3" + "1" * 32
STEP_SECONDS = 3.0
"""How long each step of a mock install takes."""


def _waiting() -> AvailableUpdate:
    return AvailableUpdate(
        commit=WAITING,
        short=WAITING[:7],
        version="2026.12.4",
        versions=[
            ReleaseVersion(
                version="2026.12.4",
                commit=WAITING,
                notes="### New\n- Brain shows updates by version, with what changed (#85)\n",
            ),
            ReleaseVersion(
                version="2026.12.3",
                commit="c" * 40,
                notes="**Includes a database change.**\n\n### Fixes\n"
                "- Chat keeps your place after a restart (#71)\n",
            ),
        ],
        behind=3,
        changes=[
            UpdateChange(
                commit="a" * 40, title="Install updates from Brain with a passkey", number=70
            ),
            UpdateChange(commit="b" * 40, title="Real engine behind chat", number=71),
        ],
        files=24,
        services=["Approval gate", "Brain"],
        needs_desk=False,
        desk_reasons=[],
        desk_command=DESK_COMMAND,
        desk_account=DESK_ACCOUNT,
        desk_recovery=DESK_RECOVERY,
    )


class MockReleases:
    """`Releases` with one update waiting (mock data) or none (live data)."""

    def __init__(
        self, bus: EventBus, *, live: bool = False, clock: Callable[[], float] = time.time
    ) -> None:
        """Publish `changed: updates` on `bus`; start empty when `live`."""
        self._bus = bus
        self._clock = clock
        self._running: tuple[AvailableUpdate, float] | None = None
        self._installed = INSTALLED
        self._installed_version: str | None = "2026.12.2"
        self._available = None if live else _waiting()
        self._last: InstallStatus | None = None
        self._challenges: dict[str, str] = {}
        self._version = 0

    def _advance(self) -> None:
        """Move a running mock install on by the clock, and finish it after its last step."""
        if self._running is None:
            return
        update, started = self._running
        phases = sorted(phase_names(update.services))
        plan = [("build", 0)] + [(kind, p) for p in phases for kind in ("install", "check")]
        total = len(plan)
        step = 1 + int((self._clock() - started) // STEP_SECONDS)
        if step <= total:
            kind, phase = plan[step - 1]
            progress = install_progress(
                {"commit": update.commit, "updated_at": started, "services": update.services},
                {
                    "release": update.commit[:12],
                    "step": step,
                    "total": total,
                    "kind": kind,
                    "phase": phase,
                    "updated_at": started,
                },
            )
            self._last = InstallStatus(
                state="installing",
                commit=update.commit,
                short=update.commit[:7],
                message="Installing. Restarting " + ", ".join(update.services) + ".",
                updated_at=datetime.fromtimestamp(started, UTC),
                services=update.services,
                progress=progress,
            )
            return
        self._running = None
        self._installed, self._installed_version = update.commit, update.version
        self._last = InstallStatus(
            state="installed",
            commit=update.commit,
            short=update.commit[:7],
            message=f"Installed {update.version or update.commit[:12]}. Every check passed.",
            updated_at=datetime.now(UTC),
            services=update.services,
        )

    def overview(self) -> UpdatesOverview:
        """The mock's state."""
        self._advance()
        return UpdatesOverview(
            installed=self._installed,
            installed_short=self._installed[:7],
            installed_version=self._installed_version,
            checked_at=datetime.now(UTC),
            check_error=None,
            available=self._available,
            last_install=self._last,
            busy=self._running is not None,
        )

    def challenge(self, commit: str) -> UpdateChallenge:
        """A random challenge for the virtual authenticator.

        Args:
            commit: The waiting update's commit.

        Returns:
            The challenge, with no WebAuthn options.

        Raises:
            NotFoundError: `commit` is not the waiting update.
        """
        if self._available is None or self._available.commit != commit:
            raise NotFoundError("That update is no longer the newest one. Refresh and try again.")
        challenge = secrets.token_urlsafe(16)
        self._challenges[challenge] = commit
        return UpdateChallenge(commit=commit, challenge=challenge)

    def install(self, commit: str, assertion: str) -> UpdatesOverview:
        """Accept the virtual authenticator's answer and start a mock install.

        Args:
            commit: The approved commit.
            assertion: The virtual authenticator's answer.

        Returns:
            The overview, now installing.

        Raises:
            StepUpRequiredError: The answer is not for a challenge issued for `commit`.
        """
        challenge = assertion.removeprefix(MOCK_ASSERTION_PREFIX)
        if (
            not assertion.startswith(MOCK_ASSERTION_PREFIX)
            or self._challenges.pop(challenge, None) != commit
            or self._available is None
        ):
            raise StepUpRequiredError("The passkey didn't match. Try again.")
        self._running, self._available = (self._available, self._clock()), None
        self._advance()
        self._version += 1
        self._bus.changed("updates")
        return self.overview()

    def fingerprint(self) -> str:
        """Bumped on every install, and on each step of a running one."""
        self._advance()
        step = self._last.progress.step if self._last and self._last.progress else 0
        return f"{self._version}:{step}:{self._last.state if self._last else ''}"
