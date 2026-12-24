"""Keep a local history of the notes.

The vault lives in a local git repository at ``_system/history.git`` (not ``.git``
in the vault root). Only the aivault user can open ``_system``. The repository holds
the text of restricted notes. Only Markdown notes are kept. A note deleted from the
vault stays in the history. Nothing is ever pushed. Notes in a folder that has its
own git repository are not kept.
"""

import os
import stat
import subprocess
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from subprocess import DEVNULL

GIT = "/usr/bin/git"
"""Path to the git executable."""

TIMEOUT_S = 120.0
"""Timeout in seconds for git commands."""

EXCLUDE = ("*", "!*/", "!*.md", ".*", "/_system/", "/inbox-untrusted/")
"""Git exclude patterns: only .md files, no hidden names, no system or inbox files.
The order matters.
"""


class HistoryError(RuntimeError):
    """Raised when a git command fails.

    The message names the step and the exit status, never git's output,
    which can hold a note's path.
    """


Run = Callable[[list[str], dict[str, str], Path], int]
"""Signature for running a command: arguments, environment, working folder; returns exit status."""


def run_git(args: list[str], env: dict[str, str], cwd: Path) -> int:
    """Run a git command and return its exit status.

    Args:
        args: Git arguments (without the ``git`` command itself).
        env: Environment variables for the subprocess.
        cwd: Working directory for the subprocess.

    Returns:
        The exit status of the git command.

    Raises:
        HistoryError: If git could not be run (OSError or timeout).
    """
    try:
        return subprocess.run(
            [GIT, *args],
            env=env,
            cwd=cwd,
            stdin=DEVNULL,
            stdout=DEVNULL,
            stderr=DEVNULL,
            timeout=TIMEOUT_S,
            check=False,
        ).returncode
    except (OSError, subprocess.TimeoutExpired):
        raise HistoryError("git did not run") from None


def snapshot(root: Path, now: datetime, run: Run = run_git) -> bool:
    """Create one commit of the notes as they are.

    Returns True when something changed, False otherwise.

    Args:
        root: The vault root directory.
        now: The current datetime for the commit message.
        run: A function to run git commands.

    Returns:
        True when something changed, False otherwise.

    Raises:
        HistoryError: If a git command fails.
    """
    git_dir = root / "_system" / "history.git"

    # Check GIT_DIR is not a symlink
    if git_dir.is_symlink():
        raise HistoryError("history folder is a link")

    # Build environment
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": "/var/empty",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_DIR": str(git_dir),
        "GIT_WORK_TREE": str(root),
    }

    # Initialize if no HEAD file
    if not (git_dir / "HEAD").exists():
        # Make git_dir.parent with mode 0o700 when it is missing
        if not git_dir.parent.exists():
            git_dir.parent.mkdir(parents=True, mode=0o700)
        status = run(["init", "--quiet"], env, root)
        if status != 0:
            raise HistoryError(f"init failed with status {status}")
        # Set GIT_DIR to mode 0o700
        os.chmod(git_dir, stat.S_IRWXU)

    # Always write GIT_DIR/info/exclude from EXCLUDE
    info_dir = git_dir / "info"
    info_dir.mkdir(parents=True, exist_ok=True)
    exclude_file = info_dir / "exclude"
    exclude_file.write_text("\n".join(EXCLUDE) + "\n")

    # Remove left-over index.lock
    lock_file = git_dir / "index.lock"
    if lock_file.exists():
        lock_file.unlink()

    # git add --all --ignore-errors -- .
    status = run(["add", "--all", "--ignore-errors", "--", "."], env, root)
    if status not in (0, 1):
        raise HistoryError(f"add failed with status {status}")

    # git diff --cached --quiet
    status = run(["diff", "--cached", "--quiet"], env, root)
    if status == 0:
        return False
    if status != 1:
        raise HistoryError(f"diff failed with status {status}")

    # git commit
    msg = f"Notes at {now:%Y-%m-%d %H:%M}"
    status = run(
        [
            "-c",
            "user.name=vault",
            "-c",
            "user.email=vault@localhost",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "--quiet",
            "--no-verify",
            "--no-gpg-sign",
            "-m",
            msg,
        ],
        env,
        root,
    )
    if status != 0:
        raise HistoryError(f"commit failed with status {status}")
    return True
