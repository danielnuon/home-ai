"""Mock platform updates for development, tests and the preview (decision 225).

With mock data one update is waiting, so the Updates page and its banner can be seen and used:
Install asks the virtual authenticator, then the install "runs" and ends installed. With live
data (the installed Brain without the real gate) nothing is waiting.
"""

import secrets
from datetime import UTC, datetime

from control_center.backends.errors import NotFoundError, StepUpRequiredError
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
        desk_command="sudo /Users/owner/home-ai/repo/scripts/install/install.sh",
    )


class MockReleases:
    """`Releases` with one update waiting (mock data) or none (live data)."""

    def __init__(self, bus: EventBus, *, live: bool = False) -> None:
        """Publish `changed: updates` on `bus`; start empty when `live`."""
        self._bus = bus
        self._installed = INSTALLED
        self._installed_version: str | None = "2026.12.2"
        self._available = None if live else _waiting()
        self._last: InstallStatus | None = None
        self._challenges: dict[str, str] = {}
        self._version = 0

    def overview(self) -> UpdatesOverview:
        """The mock's state."""
        return UpdatesOverview(
            installed=self._installed,
            installed_short=self._installed[:7],
            installed_version=self._installed_version,
            checked_at=datetime.now(UTC),
            check_error=None,
            available=self._available,
            last_install=self._last,
            busy=False,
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
        """Accept the virtual authenticator's answer and "install" at once.

        Args:
            commit: The approved commit.
            assertion: The virtual authenticator's answer.

        Returns:
            The overview, now installed.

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
        services = self._available.services
        version = self._available.version
        self._installed, self._installed_version, self._available = commit, version, None
        self._last = InstallStatus(
            state="installed",
            commit=commit,
            short=commit[:7],
            message=f"Installed {commit[:12]}. Every check passed.",
            updated_at=datetime.now(UTC),
            services=services,
        )
        self._version += 1
        self._bus.changed("updates")
        return self.overview()

    def fingerprint(self) -> str:
        """Bumped on every install."""
        return str(self._version)
