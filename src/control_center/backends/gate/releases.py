"""Platform updates on the installed Brain (C18, R-37; decision 225).

What is waiting comes from the update watcher's file, and how the latest install went from the
config applier's status file; both are plain JSON that Brain only reads. Approving goes to the
gate: it makes the passkey challenge from the release descriptor and, once the passkey answers,
signs the install record the applier acts on. Brain never writes anything the applier trusts.
"""

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from aiplatform.approval_gate.client import GateClient, GateRefusedError
from aiplatform.release.impact import (
    BY_LABEL,
    DESK_ACCOUNT,
    DESK_RECOVERY,
    SERVICES,
    desk_command_for,
)
from control_center.backends.errors import NotFoundError, RefusedError, StepUpRequiredError
from control_center.contract.release import (
    AvailableUpdate,
    FactoryItem,
    InstallProgress,
    InstallStatus,
    InstallStep,
    ReleaseVersion,
    UpdateChallenge,
    UpdateChange,
    UpdatesOverview,
)

AVAILABLE_PATH = Path("/var/aiplatform/updates/available.json")
STATUS_PATH = Path("/var/aiplatform/release/status.json")
PROGRESS_NAME = "progress.json"
"""Beside the status file: the step `install.sh --apply-release` is on (decision 228)."""
QUEUE_SECONDS = 60
"""How long a sent approval shows as queued before the applier's own status takes over."""
ENDED = ("installed", "rolled_back", "failed", "refused")


def _when(seconds: Any) -> datetime | None:
    return datetime.fromtimestamp(float(seconds), UTC) if seconds is not None else None


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _factory_items(update: dict[str, Any]) -> list[FactoryItem]:
    """What the factory merged in this release, or nothing when any row is off.

    A partial list would read as the whole one, so one bad row, or a task or commit named twice,
    drops them all. The rest of the update still shows.
    """
    rows = update.get("factory_items")
    fields = set(FactoryItem.model_fields)
    if not isinstance(rows, list):
        return []
    if any(not isinstance(row, dict) or set(row) != fields for row in rows):
        return []
    try:
        items = [FactoryItem.model_validate(row) for row in rows]
    except ValidationError:
        return []
    distinct = min(len({i.item for i in items}), len({i.commit for i in items}))
    return items if distinct == len(items) else []


def available_update(data: dict[str, Any]) -> AvailableUpdate | None:
    """The waiting update from the watcher's file, or None."""
    update = data.get("update")
    if not isinstance(update, dict):
        return None
    labels = [str(s) for s in update.get("services", [])]
    reasons = [str(r) for r in update.get("desk_only", [])]
    commit = str(update.get("commit", ""))
    return AvailableUpdate(
        commit=commit,
        short=commit[:7],
        version=str(update["version"]) if update.get("version") else None,
        versions=[
            ReleaseVersion(
                version=str(v.get("version", "")),
                commit=str(v.get("commit", "")),
                notes=str(v.get("notes", "")),
            )
            for v in update.get("versions", [])
            if isinstance(v, dict)
        ],
        behind=int(update.get("behind", 0)),
        changes=[
            UpdateChange(
                commit=str(c.get("commit", "")),
                title=str(c.get("title", "")),
                number=c.get("number"),
            )
            for c in update.get("changes", [])
            if isinstance(c, dict)
        ],
        files=int(update.get("files", 0)),
        services=[BY_LABEL[label].name for label in labels if label in BY_LABEL],
        needs_desk=bool(reasons),
        desk_reasons=reasons,
        desk_command=desk_command_for(commit) if isinstance(update.get("commit"), str) else "",
        desk_account=DESK_ACCOUNT,
        desk_recovery=DESK_RECOVERY,
        factory_items=_factory_items(update),
    )


def phase_names(services: list[str]) -> dict[int, str]:
    """The affected services' names, joined, for each install phase that has any."""
    by_phase: dict[int, list[str]] = {}
    for service in SERVICES:
        if service.name in services:
            by_phase.setdefault(service.phase, []).append(service.name)
    return {phase: ", ".join(names) for phase, names in by_phase.items()}


def _step_label(kind: str, phase: int, names: dict[int, str]) -> str:
    if kind == "build":
        return "Building the release"
    if kind == "rollback":
        return "Putting the previous release back"
    what = names.get(phase, f"phase {phase}")
    return f"Restarting {what}" if kind == "install" else f"Checking {what}"


def install_progress(status: dict[str, Any], progress: dict[str, Any]) -> InstallProgress | None:
    """The progress of the install in `status`, from the installer's progress file.

    The file is ignored unless it belongs to this install (its release is the start of the
    commit being installed) and was written after the install started.

    Args:
        status: The applier's status file.
        progress: The installer's progress file; `{}` when there is none.

    Returns:
        The progress, or None.
    """
    commit = str(status.get("commit", ""))
    release = str(progress.get("release", ""))
    try:
        step, total = int(progress["step"]), int(progress["total"])
        phase = int(progress.get("phase", 0))
        fresh = float(progress.get("updated_at", 0)) >= float(status.get("updated_at", 0)) - 1
    except (KeyError, TypeError, ValueError):
        return None
    if not (release and commit.startswith(release) and fresh and 1 <= step <= total):
        return None
    kind = str(progress.get("kind", ""))
    names = phase_names([str(s) for s in status.get("services", [])])
    current = _step_label(kind, phase, names)
    steps: list[InstallStep] = []
    phases = sorted(names)
    if kind != "rollback" and total == 1 + 2 * len(phases):
        plan = [("build", 0)] + [(k, p) for p in phases for k in ("install", "check")]
        for index, (k, p) in enumerate(plan, start=1):
            label = _step_label(k, p, names)
            if index < step:
                steps.append(InstallStep(label=label, state="done"))
            elif index == step:
                steps.append(InstallStep(label=label, state="running"))
            else:
                steps.append(InstallStep(label=label, state="waiting"))
    return InstallProgress(step=step, total=total, current=current, steps=steps)


class FileReleases:
    """`Releases` over the watcher's and applier's files and the real gate."""

    def __init__(
        self,
        client: GateClient,
        available: Path = AVAILABLE_PATH,
        status: Path = STATUS_PATH,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Read `available` and `status`; approve through `client`."""
        self._client = client
        self._available = available
        self._status = status
        self._clock = clock
        self._queued: tuple[str, float] | None = None

    def _last_install(self) -> InstallStatus | None:
        data = _read(self._status)
        if self._queued:
            commit, at = self._queued
            ours = data.get("commit") == commit and float(data.get("updated_at", 0)) >= at
            if not ours and self._clock() - at < QUEUE_SECONDS:
                return InstallStatus(
                    state="queued",
                    commit=commit,
                    short=commit[:7],
                    message="Approved. Waiting for the installer to pick it up.",
                    updated_at=datetime.fromtimestamp(at, UTC),
                    services=[],
                )
        if not data.get("state"):
            return None
        commit = str(data.get("commit", ""))
        progress = None
        if data["state"] == "installing":
            progress = install_progress(data, _read(self._status.parent / PROGRESS_NAME))
        return InstallStatus(
            state=data["state"],
            commit=commit,
            short=commit[:7],
            message=str(data.get("message", "")),
            updated_at=_when(data.get("updated_at")) or datetime.now(UTC),
            services=[str(s) for s in data.get("services", [])],
            progress=progress,
        )

    def overview(self) -> UpdatesOverview:
        """What the watcher and applier last wrote."""
        data = _read(self._available)
        last = self._last_install()
        busy = last is not None and last.state not in ENDED
        installed = data.get("installed")
        version = data.get("installed_version")
        available = available_update(data)
        if last and last.state == "installed" and available and available.commit == last.commit:
            installed, version = last.commit, available.version
            available = None  # installed since the watcher's last check
        return UpdatesOverview(
            installed=installed,
            installed_short=str(installed)[:7] if installed else None,
            installed_version=str(version) if version else None,
            checked_at=_when(data.get("checked_at")),
            check_error=data.get("error"),
            available=available,
            last_install=last,
            busy=busy,
        )

    def _waiting(self, commit: str) -> dict[str, Any]:
        data = _read(self._available)
        update = available_update(data)
        if update is None or update.commit != commit:
            raise NotFoundError("That update is no longer the newest one. Refresh and try again.")
        if update.needs_desk:
            raise RefusedError("This update needs the desk: " + " ".join(update.desk_reasons))
        return data

    def challenge(self, commit: str) -> UpdateChallenge:
        """The gate's passkey options for this release.

        Args:
            commit: The waiting update's full commit id.

        Returns:
            The challenge and its WebAuthn options.

        Raises:
            RefusedError: The gate refused (no passkey yet, or unreachable).
        """
        data = self._waiting(commit)
        try:
            options = self._client.call(
                "release_options", commit=commit, from_commit=data.get("installed") or ""
            )
        except GateRefusedError as error:
            raise RefusedError(str(error)) from None
        public_key = options["public_key"]
        return UpdateChallenge(
            commit=commit, challenge=str(public_key["challenge"]), public_key=public_key
        )

    def install(self, commit: str, assertion: str) -> UpdatesOverview:
        """Send the passkey's answer to the gate.

        Args:
            commit: The commit the Owner approved.
            assertion: `{"id", "response"}` from `navigator.credentials.get`, as JSON.

        Returns:
            The overview, with the install queued.

        Raises:
            StepUpRequiredError: The gate refused the passkey.
            RefusedError: The answer is malformed or the gate is unreachable.
        """
        self._waiting(commit)
        try:
            answer = json.loads(assertion)
            credential_id, response = str(answer["id"]), dict(answer["response"])
        except (ValueError, KeyError, TypeError):
            raise RefusedError("The passkey's answer was malformed.") from None
        try:
            result = self._client.call(
                "approve_release", credential_id=credential_id, response=response
            )
        except GateRefusedError as error:
            if error.code == "step_up_refused":
                raise StepUpRequiredError(str(error)) from None
            raise RefusedError(str(error)) from None
        if result.get("commit") != commit:
            raise RefusedError("The gate approved a different release. Nothing was installed.")
        self._queued = (commit, self._clock())
        return self.overview()

    def fingerprint(self) -> str:
        """The three files' change times, and whether a queued approval is still shown."""
        stamps = []
        for path in (self._available, self._status, self._status.parent / PROGRESS_NAME):
            try:
                stamps.append(str(path.stat().st_mtime_ns))
            except OSError:
                stamps.append("-")
        queued = bool(self._queued and self._clock() - self._queued[1] < QUEUE_SECONDS)
        return ":".join([*stamps, str(queued)])
