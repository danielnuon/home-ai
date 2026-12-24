"""The config applier's release path (C18, R-37; decision 225): install what the Owner approved.

Runs as root. Each tick it takes the gate's `install_release` records from its own inbox
(`/var/aiplatform/gate/control/release/`, a folder the watchdog never reads) and, for each:

1. checks the gate's Ed25519 signature, the action, the expiry, and that the id is new;
2. checks the passkey assertion inside it against the pinned passkeys (`passkeys.py`), that the
   assertion signed this exact descriptor, and that the installed commit is still the one the
   Owner approved the update over;
3. copies the commit out of the Owner's clone as a git bundle, made by the Owner's account, into
   a root-owned repository, and checks out that exact commit (git checks every object's hash);
4. refuses changes that belong to the desk (`impact.py`);
5. runs that commit's installer with `--apply-release`: it builds the release beside the current
   one, switches the links, restarts only the affected services and runs their phases' checks;
6. on a failed step, runs `--rollback`, which points the links back and restarts the same
   services, and reports what failed.

Progress goes to `/var/aiplatform/release/status.json`, which Brain reads, and every outcome
to the audit log. Nothing here runs a command as the Owner except git in the Owner's own clone.
"""

import json
import os
import re
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from aiplatform.audit_logger.client import AuditSink
from aiplatform.control_records import ControlRecord, RecordError, verify_record
from aiplatform.release.descriptor import COMMIT, ReleaseDescriptor
from aiplatform.release.impact import (
    BY_LABEL,
    DESK_ACCOUNT,
    DESK_COMMAND,
    DESK_RECOVERY,
    Impact,
    assess,
)
from aiplatform.release.passkeys import ApprovalError, load_pinned, verify_approval

APPLIER_ACTIONS = frozenset({"install_release"})
SELF_LABEL = "com.aiplatform.config-applier"
INSTALL_REF = "refs/aiplatform/install"
SEEN_LIMIT = 500
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
FAIL_LINE = re.compile(r" +FAIL +(\S.*)")
FILE_PATH = re.compile(r"(?:/(?:Users|var|private|tmp|opt|Volumes|home)/|~/)[^\s),]*")
LOG_TAIL = 65_536

State = Literal["verifying", "installing", "installed", "rolled_back", "failed", "refused"]


class CommandError(RuntimeError):
    """A command failed; the message holds the end of its output."""


class Shell(Protocol):
    """Runs commands; the real one is `SubprocessShell`, tests use a fake."""

    def run(
        self,
        args: Sequence[str],
        *,
        user: str | None = None,
        env: Mapping[str, str] | None = None,
        log: Path | None = None,
    ) -> bytes:
        """Run `args`, as `user` when given, and return its standard output.

        With `log`, output and errors are appended to that file instead and b"" is returned.
        """
        ...


class SubprocessShell:
    """Runs commands with `subprocess`, dropping to another account when asked."""

    def run(
        self,
        args: Sequence[str],
        *,
        user: str | None = None,
        env: Mapping[str, str] | None = None,
        log: Path | None = None,
    ) -> bytes:
        """Run `args`, as `user` when given (root drops to that account).

        Args:
            args: The command and its arguments.
            user: The account to run as, or None for this process's own.
            env: Variables added to a minimal environment.
            log: A file to append output and errors to, instead of capturing them.

        Returns:
            The command's standard output, or b"" when it went to `log`.

        Raises:
            CommandError: It exited with a non-zero status.
        """
        environment = {"PATH": PATH, "LANG": "en_US.UTF-8"}
        if "HOME" in os.environ:
            environment["HOME"] = os.environ["HOME"]
        environment.update(env or {})
        drop: dict[str, Any] = {}
        if user is not None:
            environment["HOME"] = f"/Users/{user}"
            drop = {"user": user, "group": "staff", "extra_groups": []}
        if log is not None:
            with log.open("ab") as out:
                done = subprocess.run(
                    list(args), env=environment, stdout=out, stderr=out, check=False, **drop
                )
            if done.returncode:
                raise CommandError(f"{args[0]} exited with {done.returncode}; log: {log}")
            return b""
        done = subprocess.run(list(args), env=environment, capture_output=True, check=False, **drop)
        if done.returncode:
            tail = done.stderr.decode(errors="replace").strip()[-400:]
            raise CommandError(f"{' '.join(args[:3])} exited with {done.returncode}: {tail}")
        output: bytes = done.stdout
        return output


@dataclass
class ApplierPaths:
    """Where the applier reads and writes; the defaults are the Mac's."""

    inbox: Path = Path("/var/aiplatform/gate/control/release")
    gate_key: Path = Path("/etc/aiplatform/gate-signing.pub")
    pinned: Path = Path("/etc/aiplatform/release-passkeys.json")
    state: Path = Path("/var/aiplatform/release")
    owner_repo: Path = Path("/Users/owner/home-ai/repo")
    base: Path = Path("/opt/aiplatform")
    logs: Path = Path("/var/log/aiplatform/config-applier")

    @property
    def repo(self) -> Path:
        """The root-owned repository releases are built from."""
        return self.state / "repo"

    @property
    def status(self) -> Path:
        """What Brain shows under the update."""
        return self.state / "status.json"


def installed_commit(base: Path) -> str:
    """The full commit id of the installed release, or "" if it was not recorded."""
    try:
        commit = (base / "current" / "COMMIT").read_text().strip()
    except OSError:
        return ""
    return commit if COMMIT.match(commit) else ""


def write_json(path: Path, data: Any) -> None:
    """Write JSON atomically, readable by every account (it holds no secret)."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.chmod(0o644)
    temporary.replace(path)


class Refused(Exception):
    """The approval or the release was refused before anything changed."""


@dataclass
class Applier:
    """Installs approved releases. `tick()` handles everything waiting."""

    paths: ApplierPaths
    shell: Shell
    audit: AuditSink
    owner: str = "owner"
    clock: Callable[[], float] = time.time
    restart_self: bool = field(default=False, init=False)
    """Set when an installed release changed the applier itself; `serve` restarts it."""

    # The inbox ----------------------------------------------------------------------------

    def _seen(self) -> list[str]:
        try:
            seen = json.loads((self.paths.state / "seen.json").read_text())
        except (OSError, ValueError):
            return []
        return [str(s) for s in seen] if isinstance(seen, list) else []

    def _file(self, path: Path, folder: str) -> None:
        target = self.paths.inbox / folder
        target.mkdir(exist_ok=True)
        path.replace(target / path.name)

    def take(self) -> list[ControlRecord]:
        """Verify the gate's signature on every waiting record and move each out of the inbox.

        Returns:
            The records to act on, oldest first.
        """
        try:
            public_key = self.paths.gate_key.read_text().strip()
        except OSError:
            return []
        seen = self._seen()
        accepted: list[ControlRecord] = []
        for path in sorted(self.paths.inbox.glob("*.json"), key=lambda p: p.stat().st_mtime):
            try:
                record = verify_record(
                    json.loads(path.read_text()), public_key, APPLIER_ACTIONS, self.clock()
                )
                reason = "already acted on" if record.id in seen else ""
            except (RecordError, ValueError, OSError) as error:
                reason = str(error)
            if reason:
                self._emit("release_record", path.name, "rejected", reason=reason)
                self._file(path, "rejected")
                continue
            seen.append(record.id)
            accepted.append(record)
            self._file(path, "done")
        if accepted:
            write_json(self.paths.state / "seen.json", seen[-SEEN_LIMIT:])
        return accepted

    def tick(self) -> None:
        """Install every approved release waiting in the inbox."""
        for record in self.take():
            self.apply(record)

    # One release --------------------------------------------------------------------------

    def _emit(self, event: str, target: str, result: str, **detail: Any) -> None:
        self.audit.emit(
            {
                "event": event,
                "component": "config-applier",
                "actor": {"account": "root", "via": "applier"},
                "target": target,
                "result": result,
                "detail": detail,
            }
        )

    def _status(
        self, state: State, descriptor: ReleaseDescriptor | None, message: str, **more: Any
    ) -> None:
        write_json(
            self.paths.status,
            {
                "state": state,
                "commit": descriptor.commit if descriptor else "",
                "from_commit": descriptor.from_commit if descriptor else "",
                "message": message,
                "updated_at": self.clock(),
                **more,
            },
        )

    def _verify(self, record: ControlRecord) -> ReleaseDescriptor:
        try:
            descriptor = verify_approval(
                record.detail, load_pinned(self.paths.pinned), self.clock()
            )
        except ApprovalError as error:
            raise Refused(str(error)) from None
        if descriptor.commit != record.target:
            raise Refused("The gate's record names a different commit from the passkey's.")
        if descriptor.from_commit != installed_commit(self.paths.base):
            raise Refused(
                "Another release was installed after you approved this one. Tap Install again."
            )
        return descriptor

    def _owner_git(self, *args: str) -> bytes:
        return self.shell.run(["git", "-C", str(self.paths.owner_repo), *args], user=self.owner)

    def _git(self, *args: str) -> bytes:
        return self.shell.run(["git", "-C", str(self.paths.repo), *args])

    def fetch(self, commit: str) -> None:
        """Copy `commit` from the Owner's clone into the root-owned repository and check it out.

        The Owner's account writes the bundle to a pipe; root reads it as data and checks every
        object's hash as it fetches, so nothing in the Owner's clone runs as root.

        Args:
            commit: The approved commit's full id.

        Raises:
            Refused: The commit is not in the Owner's clone, or arrived as something else.
        """
        try:
            self._owner_git("cat-file", "-e", f"{commit}^{{commit}}")
        except CommandError:
            raise Refused(
                "That commit is not in the Mac's clone. Wait for the next check."
            ) from None
        if self._owner_git("rev-parse", "--is-shallow-repository").strip() == b"true":
            raise Refused(
                "The Mac's clone is missing older history, so the update cannot be copied yet. "
                "The update check completes it within 15 minutes; then tap Install again."
            )
        self._owner_git("update-ref", INSTALL_REF, commit)
        bundle = self._owner_git("bundle", "create", "-", INSTALL_REF)
        self.paths.state.mkdir(parents=True, exist_ok=True)
        if not (self.paths.repo / ".git").exists():
            self.shell.run(["git", "init", "--quiet", str(self.paths.repo)])
        incoming = self.paths.state / "incoming.bundle"
        incoming.write_bytes(bundle)
        try:
            self._git("fetch", "--quiet", "--force", str(incoming), f"{INSTALL_REF}:{INSTALL_REF}")
        finally:
            incoming.unlink(missing_ok=True)
        got = self._git("rev-parse", "--verify", f"{INSTALL_REF}^{{commit}}").decode().strip()
        if got != commit:
            raise Refused("The clone handed over a different commit from the one you approved.")
        self._git("-c", "advice.detachedHead=false", "checkout", "--quiet", "--force", commit)
        self._git("clean", "--quiet", "-fdx")

    def changed_files(self, descriptor: ReleaseDescriptor) -> list[str]:
        """Paths changed since the installed commit; every path when that is unknown."""
        if descriptor.from_commit:
            try:
                out = self._git("diff", "--name-only", descriptor.from_commit, descriptor.commit)
                return out.decode().split()
            except CommandError:
                pass
        return self._git("ls-tree", "-r", "--name-only", descriptor.commit).decode().split()

    def _installer(self, mode: str, impact: Impact, log: Path) -> None:
        restart = [label for label in impact.services if label != SELF_LABEL]
        self.shell.run(
            ["/bin/bash", str(self.paths.repo / "scripts/install/install.sh"), mode],
            env={
                "ASSUME_YES": "1",
                "AIP_APPLIER": "1",
                "OWNER": self.owner,
                "AIP_PHASES": " ".join(str(p) for p in impact.phases),
                "AIP_RESTART": " ".join(restart),
            },
            log=log,
        )

    def apply(self, record: ControlRecord) -> State:
        """Verify, build, switch, restart, check, and roll back on a failure.

        Args:
            record: A gate-signed `install_release` record.

        Returns:
            How it ended.
        """
        descriptor: ReleaseDescriptor | None = None
        self._status("verifying", None, "Checking your approval.")
        try:
            descriptor = self._verify(record)
            self.fetch(descriptor.commit)
            impact = assess(self.paths.repo / "src", self.changed_files(descriptor))
            self._refuse_desk_only(impact)
        except (Refused, CommandError) as error:
            self._status("refused", descriptor, str(error))
            self._emit("release_install", record.target, "refused", reason=str(error))
            return "refused"

        self.paths.logs.mkdir(parents=True, exist_ok=True)
        log = self.paths.logs / f"install-{record.id}.log"
        names = impact.names()
        self._status(
            "installing",
            descriptor,
            "Installing. " + (f"Restarting {', '.join(names)}." if names else "No restarts."),
            services=names,
            log=str(log),
        )
        self._emit("release_install", descriptor.commit, "started", services=impact.services)
        try:
            self._installer("--apply-release", impact, log)
        except CommandError as error:
            return self._roll_back(descriptor, impact, log, str(error))
        self._status(
            "installed",
            descriptor,
            f"Installed {descriptor.commit[:12]}. Every check passed.",
            services=names,
            log=str(log),
        )
        self._emit("release_install", descriptor.commit, "installed", services=impact.services)
        self.restart_self = SELF_LABEL in impact.services
        return "installed"

    @staticmethod
    def _refuse_desk_only(impact: Impact) -> None:
        """Refuse a release that changes the desk's files, naming the command to run there.

        Args:
            impact: What the release changes.

        Raises:
            Refused: The release needs the desk.
        """
        if impact.desk_only:
            raise Refused(
                "This update needs the desk. "
                + " ".join(impact.desk_only)
                + f" From {DESK_ACCOUNT}: {DESK_COMMAND}. {DESK_RECOVERY}"
            )

    def _roll_back(
        self, descriptor: ReleaseDescriptor, impact: Impact, log: Path, why: str
    ) -> State:
        check = _failed_check(log)  # Before the rollback, which writes to the same log.
        cause = f"This check failed: {check}. The" if check else "A check failed, so the"
        try:
            self._installer("--rollback", impact, log)
        except CommandError as error:
            message = f"The install failed and so did the rollback ({error}). Check at the desk."
            self._status("failed", descriptor, message, log=str(log))
            self._emit("release_install", descriptor.commit, "failed", reason=why)
            return "failed"
        self._status(
            "rolled_back",
            descriptor,
            f"{cause} previous release is back in place. Nothing else changed.",
            log=str(log),
            services=impact.names(),
        )
        self._emit("release_install", descriptor.commit, "rolled_back", reason=why)
        return "rolled_back"


def _failed_check(log: Path) -> str:
    """Name the first check that failed in the end of an install log.

    Args:
        log: The installer's log; what it holds is shown to the Owner, so paths are left out.

    Returns:
        At most 160 printable characters, or "" when no failed check is found.
    """
    try:
        with log.open("rb") as file:
            file.seek(max(0, log.stat().st_size - LOG_TAIL))
            text = file.read(LOG_TAIL).decode(errors="replace")
    except OSError:
        return ""
    for line in text.split("\n"):
        if found := FAIL_LINE.fullmatch(line.rstrip("\r")):
            shown = "".join(c for c in found[1] if c.isprintable())
            return FILE_PATH.sub("a file", shown)[:160].strip()
    return ""


def serve(applier: Applier, interval: float = 3.0) -> None:
    """Run the applier until launchd stops it; restart through launchd after a self-update."""
    applier.paths.state.mkdir(parents=True, exist_ok=True)
    while True:
        applier.tick()
        if applier.restart_self:
            applier.shell.run(["launchctl", "kickstart", "-k", f"system/{SELF_LABEL}"])
            return
        time.sleep(interval)


def service_names(labels: Sequence[str]) -> list[str]:
    """The Owner-facing names of service labels, skipping unknown ones."""
    return [BY_LABEL[label].name for label in labels if label in BY_LABEL]


def running_as_root() -> bool:
    """Whether this process is root, as the applier must be."""
    return os.geteuid() == 0
