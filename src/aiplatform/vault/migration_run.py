"""The desk command that moves ``personal.db``'s internal tables into the vault (spec v2 10).

Run by the Owner at the desk with sudo, after the dry run has been read:

- ``python -m aiplatform.vault.migration_run`` counts and checks, and writes nothing.
- ``python -m aiplatform.vault.migration_run --apply`` writes the notes and then the marker.

Stop the tool server first (``launchctl bootout system/com.aiplatform.tool-server``) and start it
again after: it is the only writer of these tables, and a record written during the move would be
hidden by the marker. ``--apply`` refuses while it answers.

A run that stops leaves notes in the vault, which nothing uses yet, and ``--apply`` can be run
again. When notes of an earlier run differ from the records by then, it writes nothing and says how
many. They are old copies if a record changed in between, but they can also hold the Owner's own
edits, if a finished move was undone by taking the marker away. Only ``--apply --set-aside`` goes
on: it moves them to ``internal/stopped-move-<time>/`` first (``migration_write.set_aside``),
deletes nothing, and counts them as ``set_aside`` in the summary.

Root reads the database (its folder belongs to the tool server's user), and a child process with
the Owner's user and groups writes the vault. The marker is written last, by root, only when the
child's counts equal the dry run's.
"""

import argparse
import json
import os
import pwd
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from collections.abc import Callable
from datetime import UTC as _UTC
from datetime import datetime
from pathlib import Path

from aiplatform.personal.store import DEFAULT_PATH
from aiplatform.vault import cutover, migrate, migration_check, migration_source
from aiplatform.vault.cutover import MARKER
from aiplatform.vault.layout import VAULT_ROOT

TOOLS_SOCKET = Path("/var/aiplatform/tools/sessions.sock")
"""Where the tool server listens (``tool_server.__main__.DEFAULT_SESSIONS``)."""
OWNER = "owner"
VAULT_GROUP = "vault-internal"
CHILD_SECONDS = 300

Child = Callable[[list[str], bytes], "subprocess.CompletedProcess[bytes]"]
"""``(argv, stdin bytes)`` -> the finished child; tests pass their own."""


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


def _tools_answer(path: Path) -> bool:
    """Check if a Unix-socket at ``path`` accepts connections."""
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


def tools_running(path: Path = TOOLS_SOCKET) -> bool:
    """Whether the tool server answers: a Unix-socket connect to ``path`` within 2 seconds.

    ``FileNotFoundError`` and ``ConnectionRefusedError`` mean it is stopped. Any other error,
    a timeout included, counts as running, so an unclear answer never starts the move.

    Args:
        path: The tool server's socket.

    Returns:
        False only when nothing listens there.
    """
    for i in range(3):
        if _tools_answer(path):
            return True
        if i < 2:
            time.sleep(0.5)
    return False


def _snapshot(db: Path) -> list[tuple[str, str, str, str]]:
    """The rows of ``db`` as notes, read without ever writing or creating the file."""
    if not db.is_file():
        raise migrate.MigrationError("There is no personal.db at that path.")
    conn = sqlite3.connect(f"file:{urllib.parse.quote(str(db))}?mode=ro", uri=True)
    try:
        return migration_source.snapshot_notes(conn)
    finally:
        conn.close()


def _check_answer(done: "subprocess.CompletedProcess[bytes]", counts: object) -> int:
    """How many old copies the child moved out of the way.

    Refuses unless it wrote and read back every note; its own words are never shown.
    """
    try:
        answer = json.loads(done.stdout)
    except (RecursionError, ValueError):
        answer = None
    if isinstance(answer, dict) and type(old := answer.get("old")) is int:
        raise migrate.MigrationError(
            f"Notes from an earlier move that differ from the records: {old}. Nothing was written. "
            "If you haven't edited them, run again with --set-aside."
        )
    if done.returncode != 0 or not isinstance(answer, dict) or answer.get("ok") is not True:
        raise migrate.MigrationError("The vault writer failed; nothing was switched over.")
    moved = answer.get("set_aside")
    if type(moved) is not int:
        raise migrate.MigrationError("The vault writer failed; nothing was switched over.")
    if answer.get("counts") != counts:
        raise migrate.MigrationError("The vault writer's counts differ; nothing was switched over.")
    return moved


def _refuse_while(writer_running: Callable[[], bool]) -> None:
    """Refuse while the tool server could still write a record."""
    if writer_running():
        raise migrate.MigrationError(
            "Stop the tool server first; it could change a record during the move."
        )


def run(  # noqa: PLR0913 -- the three paths, the switch and two injected effects
    db: Path,
    root: Path,
    marker: Path,
    *,
    apply: bool,
    set_aside: bool = False,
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
    summary's; its ``set_aside`` count goes into the answer. Then ``writer_running()`` must still
    be False and a second ``snapshot_notes`` of ``db`` must equal the first. Only then
    ``cutover.write_marker`` runs, and ``"applied"`` becomes True. No rows at all is a valid batch:
    the child still runs and the marker is still written.

    Args:
        db: ``personal.db``; it must exist.
        root: The vault root.
        marker: The marker file.
        apply: Write the notes and the marker.
        set_aside: Let the child move notes of an earlier run that differ out of the way.
        child: How the child process is started.
        writer_running: Whether anything could still write the tables.

    Returns:
        The summary: ``version``, ``counts``, ``total``, ``bytes`` and ``applied``, and after a real
        run ``set_aside``, the notes of an earlier run that were moved out of the way.

    Raises:
        MigrationError: Already moved, no database, bad rows, a writer still running, notes of an
            earlier run that differ (with how many), a child that failed or disagreed, or rows that
            changed during the move. The message never holds a title, an id or the child's own
            output.
    """  # noqa: DOC502, DOC503 migrate.MigrationError, also from the helpers
    if cutover.moved(marker):
        raise migrate.MigrationError("The records were already moved.")
    notes = _snapshot(db)
    counts = migration_check.manifest(notes)
    summary = migration_check.dry_run_summary(notes) | {"applied": False}
    if not apply:
        return summary
    _refuse_while(writer_running)
    request = json.dumps({"root": str(root), "notes": notes, "set_aside": set_aside}).encode(
        "utf-8"
    )
    done = child([sys.executable, "-I", "-m", "aiplatform.vault.migration_write"], request)
    moved = _check_answer(done, counts)
    _refuse_while(writer_running)
    if _snapshot(db) != notes:
        raise migrate.MigrationError("A record changed during the move; nothing was switched over.")
    cutover.write_marker(counts, datetime.now(_UTC), marker)
    return summary | {"applied": True, "set_aside": moved}


def _stopped(reason: str) -> int:
    """Say why nothing was switched over; the exit status."""
    print(f"Migration stopped: {reason}", file=sys.stderr)  # noqa: T201
    return 1


def main(argv: list[str] | None = None) -> int:
    """Run from the command line, with ``--apply``, ``--set-aside`` and three paths.

    ``--db``, ``--root`` and ``--marker`` default to ``DEFAULT_PATH``, ``VAULT_ROOT`` and
    ``MARKER``. Prints the summary as indented JSON and returns 0, or prints ``Migration stopped:
    <reason>`` to stderr and returns 1 for a ``MigrationError``, ``sqlite3.Error``, ``OSError``,
    ``subprocess.TimeoutExpired`` or ``KeyError`` (no such user or group); for the last four the
    reason is the exception's class name only. ``--apply`` needs root (``os.geteuid() == 0``), and
    ``--set-aside`` needs ``--apply``.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        The exit status.
    """
    parser = argparse.ArgumentParser(prog="python -m aiplatform.vault.migration_run")
    parser.add_argument("--apply", action="store_true", help="write the notes and the marker")
    parser.add_argument(
        "--set-aside", action="store_true", help="move differing notes of an earlier run away first"
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--root", type=Path, default=VAULT_ROOT)
    parser.add_argument("--marker", type=Path, default=MARKER)
    args = parser.parse_args(argv)
    if args.set_aside and not args.apply:
        return _stopped("--set-aside needs --apply")
    if args.apply and os.geteuid() != 0:
        return _stopped("--apply needs sudo")
    try:
        summary = run(args.db, args.root, args.marker, apply=args.apply, set_aside=args.set_aside)
    except migrate.MigrationError as exc:
        return _stopped(str(exc))
    except (KeyError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        # Its text may quote a path or a row.
        return _stopped(type(exc).__name__)
    print(json.dumps(summary, indent=2))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
