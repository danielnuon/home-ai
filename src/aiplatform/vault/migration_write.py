"""Writing migrated notes into the vault, as the Owner (spec v2 7.4, Phase 2).

``migration_run`` (root, at the desk) starts this module as a child process with the Owner's user
and groups, so a trick played with links inside the vault can never make root write a file. The
notes come in on stdin as one JSON object; one JSON line with counts goes out on stdout.

Nothing is ever replaced. A note already there with the same bytes counts as present, which makes
a second run finish a first one that was cut off. A note that holds only the start of the wanted
bytes is what a killed run leaves; it is written again. Any other file at a wanted path refuses
the whole batch before the first write. Queue tasks mg3a and mg3b write the bodies.
"""

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import IO, NoReturn

MAX_INPUT_BYTES = 64 * 1024 * 1024
FOLDER_MODE = 0o2770

Entry = tuple[str, str, str, str]
"""``(table, row id, rel, text)`` as ``migration_source.snapshot_notes`` returns it."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def write_notes(root: Path, notes: Sequence[Entry]) -> dict[str, int]:
    """Write every note under ``<root>/internal`` and check each one by reading it back.

    In order:

    1. ``migration_check.manifest`` accepts the whole batch, and each ``rel`` is exactly
       ``FOLDERS[table] + "/" + <name>`` with a ``.md`` name that ``layout.parts`` accepts.
    2. Look at every path first, through ``layout.open_note``: missing is fine, the same UTF-8
       bytes are fine, and so is a file of this user that holds a strict prefix of them (also
       none), which step 4 unlinks first. Anything else refuses the batch with nothing written.
    3. Make the missing folders below ``notes/`` one level at a time with ``os.mkdir(name,
       dir_fd=...)`` from ``layout._walk``, then ``os.chmod`` to :data:`FOLDER_MODE` (the group
       comes from the parent folder). ``internal/notes`` and ``internal/projects`` must exist.
    4. Create each missing note with ``layout._open_leaf(parent, name, create=True)``, write all
       its bytes and ``os.fsync`` it. A failed write removes that one file.
    5. ``migration_check.check_notes`` reads every note back through ``layout.open_note``.

    Args:
        root: The vault root.
        notes: The rendered batch.

    Returns:
        Verified notes per table.

    Raises:
        MigrationError: A bad batch, a different file already at a path, an unsafe folder, or a
            note that doesn't read back. The message names a table at most.
        OSError: The disk refused a write.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, notes
    _not_written("mg3a-write-notes")


def main(stdin: IO[bytes] | None = None, stdout: IO[str] | None = None) -> int:
    """Read ``{"root": <text>, "notes": [[table, id, rel, text], ...]}`` and write the notes.

    Refuses to run as root (``os.geteuid() == 0``). At most :data:`MAX_INPUT_BYTES` are read;
    more, or anything not in that exact shape, is refused. ``os.umask(0o007)`` is set first.
    Prints one line: ``{"ok": true, "counts": {...}}`` and returns 0, or ``{"ok": false,
    "error": "<one of the fixed sentences>"}`` and returns 1. The fixed sentences are "Refusing
    to run as root.", "Bad input.", "The vault already has a different note, or a note could not
    be checked." (``MigrationError``) and "The disk refused a write." (``OSError``). No other
    exception is caught and no title, id or path is ever printed.

    Args:
        stdin: The request; None reads ``sys.stdin.buffer``.
        stdout: Where the line goes; None writes ``sys.stdout``.

    Returns:
        The exit status.
    """
    _ = stdin, stdout
    _not_written("mg3b-write-child")


if __name__ == "__main__":
    sys.exit(main())
