"""The desk command that moves ``personal.db``'s internal tables into the vault (spec v2 10).

Run by the Owner at the desk with sudo, after the dry run has been read:

- ``python -m aiplatform.vault.migration_run`` counts and checks, and writes nothing.
- ``python -m aiplatform.vault.migration_run --apply`` writes the notes and then the marker.

Stop the tool server first (``launchctl bootout system/com.aiplatform.tool-server``) and start it
again after: it is the only writer of these tables, and a record written during the move would be
hidden by the marker. ``--apply`` refuses while it answers.

Root reads the database (its folder belongs to the tool server's user), and a child process with
the Owner's user and groups writes the vault. The marker is written last, by root, only when the
child's counts equal the dry run's. Queue task mg4 writes the bodies.
"""

import pwd
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from aiplatform.personal.store import DEFAULT_PATH
from aiplatform.vault.cutover import MARKER
from aiplatform.vault.layout import VAULT_ROOT

TOOLS_SOCKET = Path("/var/aiplatform/tools/sessions.sock")
"""Where the tool server listens (``tool_server.__main__.DEFAULT_SESSIONS``)."""
OWNER = "owner"
VAULT_GROUP = "vault-internal"
CHILD_SECONDS = 300

Child = Callable[[list[str], bytes], "subprocess.CompletedProcess[bytes]"]
"""``(argv, stdin bytes)`` -> the finished child; tests pass their own."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def as_owner(argv: list[str], data: bytes) -> "subprocess.CompletedProcess[bytes]":
    """Run ``argv`` as the Owner with ``data`` on stdin (root only).

    ``subprocess.run`` with ``user=OWNER``, ``group`` the Owner's primary group, ``extra_groups=
    [VAULT_GROUP]``, ``env={"PATH": "/usr/bin:/bin"}``, ``cwd="/"``, ``capture_output=True``,
    ``timeout=CHILD_SECONDS``, ``check=False`` and no shell.

    Args:
        argv: The command.
        data: What the child reads on stdin.

    Returns:
        The finished child.
    """
    return subprocess.run(
        argv,
        input=data,
        user=OWNER,
        group=pwd.getpwnam(OWNER).pw_gid,
        extra_groups=[VAULT_GROUP],
        env={"PATH": "/usr/bin:/bin"},
        cwd="/",
        capture_output=True,
        timeout=CHILD_SECONDS,
        check=False,
    )


def tools_running(path: Path = TOOLS_SOCKET) -> bool:
    """Whether the tool server answers: a Unix-socket connect to ``path`` within 2 seconds.

    ``FileNotFoundError`` and ``ConnectionRefusedError`` mean it is stopped. Any other error,
    a timeout included, counts as running, so an unclear answer never starts the move.

    Args:
        path: The tool server's socket.

    Returns:
        False only when nothing listens there.
    """
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            s.connect(str(path))
    except FileNotFoundError:
        return False
    except ConnectionRefusedError:
        return False
    except OSError:
        return True
    return True


def run(  # noqa: PLR0913 -- the three paths, the switch and two injected effects
    db: Path,
    root: Path,
    marker: Path,
    *,
    apply: bool,
    child: Child = as_owner,
    writer_running: Callable[[], bool] = tools_running,
) -> dict[str, object]:
    """The dry run, and with ``apply`` the real run.

    Always: refuse if ``cutover.moved(marker)``; open ``db`` read-only (``file:<quoted
    path>?mode=ro``), take ``migration_source.snapshot_notes`` and close it. The answer starts as
    ``migration_check.dry_run_summary`` of those notes plus ``"applied": False``.

    With ``apply``: refuse first if ``writer_running()``. Then start ``[sys.executable, "-I", "-m",
    "aiplatform.vault.migration_write"]`` through ``child`` with the notes as JSON. The child must
    exit 0 and print exactly one JSON object with ``ok`` true and ``counts`` equal to the
    summary's. Then ``writer_running()`` must still be False and a second ``snapshot_notes`` of
    ``db`` must equal the first. Only then ``cutover.write_marker`` runs, and ``"applied"`` becomes
    True. No rows at all is a valid batch: the child still runs and the marker is still written.

    Args:
        db: ``personal.db``; it must exist.
        root: The vault root.
        marker: The marker file.
        apply: Write the notes and the marker.
        child: How the child process is started.
        writer_running: Whether anything could still write the tables.

    Returns:
        The summary: ``version``, ``counts``, ``total``, ``bytes`` and ``applied``.

    Raises:
        MigrationError: Already moved, no database, bad rows, a writer still running, a child
            that failed or disagreed, or rows that changed during the move. The message
            never holds a title, an id or the child's own output.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = db, root, marker, apply, child, writer_running
    _not_written("mg4-migration-run")


def main(argv: list[str] | None = None) -> int:
    """Run from the command line: ``--apply``, ``--db``, ``--root`` and ``--marker``.

    The last three default to ``DEFAULT_PATH``, ``VAULT_ROOT`` and ``MARKER``. Prints the summary
    as indented JSON and returns 0, or prints ``Migration stopped: <reason>`` to stderr and
    returns 1 for a ``MigrationError``, ``sqlite3.Error``, ``OSError`` or
    ``subprocess.TimeoutExpired``; for the last three the reason is the exception's class name
    only. ``--apply`` needs root (``os.geteuid() == 0``).

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        The exit status.
    """
    _ = argv, DEFAULT_PATH, VAULT_ROOT, MARKER
    _not_written("mg4-migration-run")


if __name__ == "__main__":
    sys.exit(main())
