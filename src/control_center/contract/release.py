"""Platform updates as Brain shows them (C18; decision 225): what is waiting, and how it went."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from control_center.contract.base import ContractModel

InstallState = Literal[
    "queued", "verifying", "installing", "installed", "rolled_back", "failed", "refused"
]


class UpdateChange(ContractModel):
    """One merged pull request (or a commit made straight on `main`)."""

    commit: str
    title: str
    number: int | None = None


class AvailableUpdate(ContractModel):
    """The newest commit on `main`, when it is not the installed one."""

    commit: str
    short: str
    behind: int
    changes: list[UpdateChange]
    files: int
    services: list[str]
    """The services installing it restarts, by name; empty when nothing needs a restart."""
    needs_desk: bool
    desk_reasons: list[str]
    desk_command: str


class InstallStatus(ContractModel):
    """The latest install the Owner approved."""

    state: InstallState
    commit: str
    short: str
    message: str
    updated_at: datetime
    services: list[str]


class UpdatesOverview(ContractModel):
    """Everything on the Updates page and its banner."""

    installed: str | None
    installed_short: str | None
    checked_at: datetime | None
    check_error: str | None
    available: AvailableUpdate | None
    last_install: InstallStatus | None
    busy: bool
    """An install is queued or running: Install is hidden until it ends."""


class UpdateChallenge(ContractModel):
    """A passkey challenge that approves installing exactly `commit`.

    With the real gate the challenge is the hash of the release descriptor (decision 225), and
    `public_key` holds the WebAuthn request options; the mock's virtual authenticator needs only
    the challenge.
    """

    commit: str
    challenge: str
    public_key: dict[str, Any] | None = None


class UpdateChallengeRequest(BaseModel):
    """Which commit the Owner is about to approve."""

    commit: str


class UpdateInstallRequest(BaseModel):
    """The passkey's answer to an update challenge, passed to the gate untouched."""

    commit: str
    assertion: str
