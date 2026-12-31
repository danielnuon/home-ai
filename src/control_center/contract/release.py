"""Platform updates as Brain shows them (C18; decision 225): what is waiting, and how it went."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from control_center.contract.base import ContractModel

InstallState = Literal[
    "queued", "verifying", "installing", "installed", "rolled_back", "failed", "refused"
]


class UpdateChange(ContractModel):
    """One merged pull request (or a commit made straight on `main`)."""

    commit: str
    title: str
    number: int | None = None


class ReleaseVersion(ContractModel):
    """One release between the installed one and the offered one (decision 228)."""

    version: str
    """Such as `2026.12.3`."""
    commit: str
    notes: str
    """Markdown: warnings in bold, then `### ` headings and `- ` lines."""


class FactoryItem(ContractModel):
    """Each factory-merged item carries its risk and audit status."""

    item: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    risk: Literal["R0", "R1", "R2"]
    audited: bool = Field(strict=True)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")


class AvailableUpdate(ContractModel):
    """The newest release on `main` that passed CI, when it is not the installed one."""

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
    desk_account: str
    desk_recovery: str
    version: str | None = None
    """The release's version, such as `2026.12.3`; None before `main` had release tags."""
    versions: list[ReleaseVersion] = Field(default_factory=list)
    """Every release since the installed one, newest first, with its notes."""
    factory_items: list[FactoryItem] = Field(default_factory=list)
    """Factory-merged items with their risk and audit status."""


class InstallStep(ContractModel):
    """One step of a running install, as the Owner reads it."""

    label: str
    """Such as "Building the release", "Restarting Brain, Approval gate", "Checking Brain"."""
    state: Literal["done", "running", "waiting"]


class InstallProgress(ContractModel):
    """Where a running install is (decision 228): step `step` of `total`."""

    step: int
    total: int
    current: str
    """The running step's label."""
    steps: list[InstallStep]
    """Every step in order; empty when the steps cannot be worked out (a rollback)."""


class InstallStatus(ContractModel):
    """The latest install the Owner approved."""

    state: InstallState
    commit: str
    short: str
    message: str
    updated_at: datetime
    services: list[str]
    progress: InstallProgress | None = None
    """While installing: the step now running, written by the installer."""


class UpdatesOverview(ContractModel):
    """Everything on the Updates page and its banner."""

    installed: str | None
    installed_short: str | None
    installed_version: str | None = None
    """The installed release's version, or None when it has no release tag."""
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
