"""The update watcher: what is waiting on `main`, for Brain's "Update ready" (decision 225).

Runs as the Owner, as a LaunchAgent in the Owner's session, because the GitHub sign-in lives in
the Owner's keychain. Every `interval` seconds it fetches `origin/main` into the Owner's clone
(the working tree is never touched) and writes `/var/aiplatform/updates/available.json`:

- the installed commit and the newest one on `main`;
- the merged pull requests in between, by title, as "what changed";
- which services installing it would restart, and whether it needs the desk (`impact.py`).

Since decision 228 what is offered is the newest release tag on `main` (`v2026.12.3`), which CI's
release workflow makes only after every check passed, never a commit that failed CI. Each version
in between comes with its notes, read from its annotated tag, so no GitHub API call is needed. A
clone with no release tags yet falls back to the head of `main`, as before.

This file is for display. The applier works all of it out again from the commit itself.
"""

import io
import re
import tarfile
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aiplatform.release.applier import CommandError, Shell, installed_commit, write_json
from aiplatform.release.impact import assess
from aiplatform.release.version import display, newest, parse

AVAILABLE_PATH = Path("/var/aiplatform/updates/available.json")
MAX_CHANGES = 30
MERGE = re.compile(r"^Merge pull request #(\d+) from ")
SQUASH = re.compile(r"^(.*) \(#(\d+)\)$")
"""A squash-merged pull request's subject: its title and number."""


@dataclass
class Watcher:
    """Checks the Owner's clone against the installed release."""

    repo: Path
    base: Path
    out: Path
    shell: Shell
    clock: Callable[[], float] = time.time

    def _git(self, *args: str) -> bytes:
        return self.shell.run(["git", "-C", str(self.repo), *args])

    def changes(self, installed: str, latest: str) -> list[dict[str, Any]]:
        """The first-parent history from `installed` to `latest`, newest first.

        A pull request's merge commit is shown by the pull request's title and number.
        """
        span = f"{installed}..{latest}" if installed else latest
        out = self._git(
            "log",
            "--first-parent",
            f"--max-count={MAX_CHANGES}",
            "--format=%H%x1f%s%x1f%b%x1e",
            span,
        ).decode(errors="replace")
        changes: list[dict[str, Any]] = []
        for entry in filter(None, (e.strip() for e in out.split("\x1e"))):
            commit, subject, body = [*entry.split("\x1f"), "", ""][:3]
            merge = MERGE.match(subject)
            title = subject
            number = None
            squash = SQUASH.match(subject)
            if merge:
                number = int(merge.group(1))
                title = next((line.strip() for line in body.splitlines() if line.strip()), subject)
            elif squash:
                title, number = squash.group(1), int(squash.group(2))
            changes.append({"commit": commit, "title": title, "number": number})
        return changes

    def _is_ancestor(self, older: str, newer: str) -> bool:
        try:
            self._git("merge-base", "--is-ancestor", older, newer)
        except CommandError:
            return False
        return True

    def _release_tags(self, *args: str) -> list[str]:
        """Release tags matching git's `tag --list` filters, newest first."""
        tags = self._git("tag", "--list", "v*", *args).decode().split()
        return sorted((t for t in tags if parse(t)), key=lambda t: parse(t) or (0, 0, 0))[::-1]

    def version_of(self, commit: str) -> str | None:
        """The release tag on `commit`, without its `v`, or None if it has none."""
        if not commit:
            return None
        tag = newest(self._release_tags("--points-at", commit))
        return display(tag) if tag else None

    def offered(self, installed: str) -> tuple[str, str | None]:
        """The commit to offer and its release tag: the newest release on `main`.

        Without any release tag on `main` yet, the head of `main` and None. A tag that is behind
        the installed commit is never offered, as that would go backwards.
        """
        tag = newest(self._release_tags("--merged", "origin/main"))
        if tag is None:
            head = self._git("rev-parse", "--verify", "origin/main^{commit}").decode().strip()
            return head, None
        commit = self._git("rev-parse", "--verify", f"{tag}^{{commit}}").decode().strip()
        if installed and commit != installed and self._is_ancestor(commit, installed):
            return installed, None
        return commit, tag

    def versions(self, installed: str, latest: str) -> list[dict[str, Any]]:
        """Each release after `installed` up to `latest`, newest first, with its notes."""
        span = ["--merged", latest, *(["--no-merged", installed] if installed else [])]
        found: list[dict[str, Any]] = []
        for tag in self._release_tags(*span)[:MAX_CHANGES]:
            notes = self._git("tag", "--list", tag, "--format=%(contents:body)").decode().strip()
            commit = self._git("rev-parse", "--verify", f"{tag}^{{commit}}").decode().strip()
            found.append({"version": display(tag), "commit": commit, "notes": notes})
        return found

    def _impact(self, installed: str, latest: str) -> dict[str, Any]:
        if installed:
            changed = self._git("diff", "--name-only", installed, latest).decode().split()
        else:
            changed = self._git("ls-tree", "-r", "--name-only", latest).decode().split()
        archive = self._git("archive", "--format=tar", latest, "src")
        with tempfile.TemporaryDirectory() as scratch:
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(scratch, filter="data")
            impact = assess(Path(scratch) / "src", changed)
        return {
            "files": len(changed),
            "services": impact.services,
            "service_names": impact.names(),
            "desk_only": impact.desk_only,
        }

    def check(self) -> dict[str, Any]:
        """Fetch, compare and write the file Brain reads.

        Returns:
            What was written.
        """
        error = None
        try:
            # A shallow clone cannot hand the applier a complete bundle (decision 225), so the
            # first check after one is made fetches the rest of the history.
            shallow = self._git("rev-parse", "--is-shallow-repository").strip() == b"true"
            unshallow = ["--unshallow"] if shallow else []
            self._git("fetch", "--quiet", "--tags", *unshallow, "origin", "main")
        except CommandError as failure:
            error = f"Could not reach GitHub: {failure}"
        installed = installed_commit(self.base)
        result: dict[str, Any] = {
            "checked_at": self.clock(),
            "installed": installed or None,
            "installed_version": None,
            "latest": None,
            "error": error,
            "update": None,
        }
        try:
            result["installed_version"] = self.version_of(installed)
            latest, tag = self.offered(installed)
            result["latest"] = latest
            if latest != installed:
                behind = self._git(
                    "rev-list", "--count", f"{installed}..{latest}" if installed else latest
                ).decode()
                result["update"] = {
                    "commit": latest,
                    "version": display(tag) if tag else None,
                    "versions": self.versions(installed, latest) if tag else [],
                    "behind": int(behind.strip() or 0),
                    "changes": self.changes(installed, latest),
                    **self._impact(installed, latest),
                }
        except (CommandError, ValueError, tarfile.TarError) as failure:
            result["error"] = f"Could not read the clone: {failure}"
        write_json(self.out, result)
        return result


def watch(watcher: Watcher, interval: float) -> None:
    """Check now and then every `interval` seconds, until launchd stops it."""
    while True:
        watcher.check()
        time.sleep(interval)
