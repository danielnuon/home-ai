"""The update watcher: what is waiting on `main`, for Brain's "Update ready" (decision 225).

Runs as the Owner, as a LaunchAgent in the Owner's session, because the GitHub sign-in lives in
the Owner's keychain. Every `interval` seconds it fetches `origin/main` into the Owner's clone
(the working tree is never touched) and writes `/var/aiplatform/updates/available.json`:

- the installed commit and the newest one on `main`;
- the merged pull requests in between, by title, as "what changed";
- which services installing it would restart, and whether it needs the desk (`impact.py`).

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

AVAILABLE_PATH = Path("/var/aiplatform/updates/available.json")
MAX_CHANGES = 30
MERGE = re.compile(r"^Merge pull request #(\d+) from ")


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
            if merge:
                number = int(merge.group(1))
                title = next((line.strip() for line in body.splitlines() if line.strip()), subject)
            changes.append({"commit": commit, "title": title, "number": number})
        return changes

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
            self._git("fetch", "--quiet", *(["--unshallow"] if shallow else []), "origin", "main")
        except CommandError as failure:
            error = f"Could not reach GitHub: {failure}"
        installed = installed_commit(self.base)
        result: dict[str, Any] = {
            "checked_at": self.clock(),
            "installed": installed or None,
            "latest": None,
            "error": error,
            "update": None,
        }
        try:
            latest = self._git("rev-parse", "--verify", "origin/main^{commit}").decode().strip()
            result["latest"] = latest
            if latest != installed:
                behind = self._git(
                    "rev-list", "--count", f"{installed}..{latest}" if installed else latest
                ).decode()
                result["update"] = {
                    "commit": latest,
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
