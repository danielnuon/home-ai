"""Writing migrated notes into the vault, as the Owner (spec v2 7.4, Phase 2).

``migration_run`` (root, at the desk) starts this module as a child process with the Owner's user
and groups, so a trick played with links inside the vault can never make root write a file. The
notes come in on stdin as one JSON object; one JSON line with counts goes out on stdout.

A note that says it came from ``personal.db`` is a copy an earlier run left, and may no longer be
in the batch: its row was renamed, changed or deleted since, or the Owner edited the note after a
move that was then undone by taking the marker away. This module can't tell which, so it writes
nothing until the Owner says that the rows win. Then it moves such copies out of the way and never
deletes them: see :func:`set_aside`.

Otherwise nothing is ever replaced. A note already there with the same bytes counts as present,
which makes a second run finish a first one that was cut off. A note that holds only the start of
the wanted bytes is what a killed run leaves; it is written again. Any other file at a wanted path
refuses the whole batch before the first write.
"""

import errno
import json
import os
import re
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC as _UTC
from datetime import datetime
from pathlib import Path
from typing import IO

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, migrate, migration_check
from aiplatform.vault.migrate import MigrationError

MAX_INPUT_BYTES = 64 * 1024 * 1024
FOLDER_MODE = 0o2770
OLD_COPIES = "Notes from an earlier move differ from the records."

Entry = tuple[str, str, str, str]
"""``(table, row id, rel, text)`` as ``migration_source.snapshot_notes`` returns it."""


@contextmanager
def _refusals(table: str) -> Iterator[None]:
    """Turn an unsafe or missing path into a refusal that names the table and nothing else."""
    try:
        yield
    except layout.VaultPathError:
        raise MigrationError(f"a {table} note or its folder is not a plain file") from None
    except FileNotFoundError:
        raise MigrationError(f"a folder for {table} notes is missing") from None
    except OSError as exc:
        if exc.errno in {errno.ELOOP, errno.ENOTDIR}:
            raise MigrationError(f"a folder for {table} notes is a link or a file") from None
        raise


def _batch(notes: Sequence[Entry]) -> list[tuple[str, str, bytes]]:
    """The batch as ``(table, rel, wanted bytes)``, or a refusal before the vault is touched."""
    migration_check.manifest(notes)
    batch = []
    for table, _row_id, rel, text in notes:
        folder, _, name = rel.rpartition("/")
        try:
            layout.parts(rel, DataClass.INTERNAL)
            wanted = text.encode("utf-8")
        except (AttributeError, ValueError):  # not text, or half a character pair
            raise MigrationError(f"a {table} note has a bad path or text") from None
        if folder != migrate.FOLDERS[table] or not name.endswith(layout.NOTE_SUFFIX):
            raise MigrationError(f"a {table} note has a bad path or text")
        batch.append((table, rel, wanted))
    return batch


def _read_all(fd: int) -> bytes:
    """Everything in an open note; closes it."""
    with os.fdopen(fd, "rb") as src:
        return src.read()


def _is_whole(fd: int, table: str, wanted: bytes) -> bool:
    """Whether an open note holds ``wanted``; False for our own cut-off copy. Closes it."""
    ours = os.fstat(fd).st_uid == os.geteuid()
    found = _read_all(fd)
    if found == wanted:
        return True
    if ours and wanted.startswith(found):
        return False
    raise MigrationError(f"a different note is already at the path of a {table} note")


def _look(root: Path, batch: list[tuple[str, str, bytes]]) -> None:
    """Refuse the batch if a top folder is missing or any path holds something else."""
    for table in ("cases", "projects"):  # notes/ and projects/
        with _refusals(table):
            top = migrate.FOLDERS[table].split("/")[0]
            os.close(layout._walk(root, DataClass.INTERNAL, (top,)))
    for table, rel, wanted in batch:
        with _refusals(table):
            try:
                fd = layout.open_note(root, DataClass.INTERNAL, rel)
            except FileNotFoundError:
                continue
            _is_whole(fd, table, wanted)


def _open_folder(root: Path, table: str) -> int:
    """The open folder of one table's notes, made first when it is missing."""
    names = tuple(migrate.FOLDERS[table].split("/"))
    try:
        return layout._walk(root, DataClass.INTERNAL, names)
    except FileNotFoundError:
        parent = layout._walk(root, DataClass.INTERNAL, names[:-1])
    try:
        os.mkdir(names[-1], dir_fd=parent)
    finally:
        os.close(parent)
    fd = layout._walk(root, DataClass.INTERNAL, names)
    os.fchmod(fd, FOLDER_MODE)  # by descriptor: a link put there since can't redirect it
    return fd


def _write_one(parent: int, table: str, name: str, wanted: bytes) -> None:
    """Write one note, unless it is there already; looks again, as it may have changed."""
    try:
        if _is_whole(layout._open_leaf(parent, name, create=False), table, wanted):
            return
        os.unlink(name, dir_fd=parent)
    except FileNotFoundError:
        pass
    try:
        fd = layout._open_leaf(parent, name, create=True)
    except FileExistsError:
        raise MigrationError(f"a different note is already at the path of a {table} note") from None
    try:
        rest = memoryview(wanted)
        while rest:
            rest = rest[os.write(fd, rest) :]
        os.fsync(fd)
    except OSError:
        os.unlink(name, dir_fd=parent)
        raise
    finally:
        os.close(fd)


def _read_back(root: Path, rel: str) -> str:
    """A written note's exact text."""
    return _read_all(layout.open_note(root, DataClass.INTERNAL, rel)).decode("utf-8")


def _old_copies(root: Path, batch: list[tuple[str, str, bytes]]) -> list[tuple[str, str]]:
    """``(table, file name)`` of every copy in the vault that the batch wouldn't write as it is."""
    wanted = {rel: text for _, rel, text in batch}
    old = []
    for table, folder in migrate.FOLDERS.items():
        mark = re.compile(
            rb"^Migrated from personal\.db %s .+\.\r?$" % table.encode(), re.MULTILINE
        )
        with _refusals(table):
            try:
                parent = layout._walk(root, DataClass.INTERNAL, tuple(folder.split("/")))
            except FileNotFoundError:
                continue
        try:
            names = sorted(name for name in os.listdir(parent) if name.endswith(layout.NOTE_SUFFIX))
        finally:
            os.close(parent)
        for name in names:
            rel = f"{folder}/{name}"
            try:
                found = _read_all(layout.open_note(root, DataClass.INTERNAL, rel))
            except (layout.VaultPathError, FileNotFoundError):
                continue  # a link or a hidden name: not something a run of this module made
            if mark.search(found) and found != wanted.get(rel):
                old.append((table, name))
    return old


def set_aside(root: Path, notes: Sequence[Entry]) -> int:
    """Move the copies that an earlier run left and this batch doesn't have.

    A copy is a ``.md`` file directly in one of the five folders of ``migrate.FOLDERS`` with the
    line ``Migrated from personal.db <table> <id>.`` for that folder's table. One whose path and
    bytes are in the batch stays. The others go to ``internal/stopped-move-<UTC time>/<table>/``
    under their own names. The indexer reads no such folder, so Brain doesn't show them, and the
    Owner can look at them and delete them. Only call this when the Owner asked for it and there is
    no marker: a copy may hold an edit of the Owner's.

    Args:
        root: The vault root.
        notes: The rendered batch, checked as in :func:`write_notes` before anything is moved.

    Returns:
        How many were moved.

    Raises:
        MigrationError: A bad batch or an unsafe folder.
        OSError: A copy can't be read or moved.
    """  # noqa: DOC502, DOC503 the helpers and the os calls raise them
    old = _old_copies(root, _batch(notes))
    if not old:
        return 0
    aside = f"stopped-move-{datetime.now(_UTC):%Y%m%d-%H%M%S-%f}"
    top = layout._walk(root, DataClass.INTERNAL, ())
    try:
        os.mkdir(aside, dir_fd=top)
    finally:
        os.close(top)
    for table in sorted({table for table, _ in old}):
        above = layout._walk(root, DataClass.INTERNAL, (aside,))
        try:
            os.mkdir(table, dir_fd=above)
        finally:
            os.close(above)
        source = layout._walk(root, DataClass.INTERNAL, tuple(migrate.FOLDERS[table].split("/")))
        target = layout._walk(root, DataClass.INTERNAL, (aside, table))
        try:
            for name in (name for of, name in old if of == table):
                os.rename(name, name, src_dir_fd=source, dst_dir_fd=target)
        finally:
            os.close(source)
            os.close(target)
    return len(old)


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
    """  # noqa: DOC502, DOC503 the os calls raise OSError
    batch = _batch(notes)
    try:
        _look(root, batch)
    except PermissionError:  # nothing is written yet, so this is not a failed write
        raise MigrationError("the path of a note could not be checked") from None
    for table, rel, wanted in batch:
        with _refusals(table):
            parent = _open_folder(root, table)
            try:
                _write_one(parent, table, rel.rpartition("/")[2], wanted)
            finally:
                os.close(parent)
    try:
        return migration_check.check_notes(notes, lambda rel: _read_back(root, rel))
    except (ValueError, FileNotFoundError):  # an unsafe path and bad UTF-8 are ValueErrors
        raise MigrationError("a note did not read back as it was written") from None


def _request(data: bytes) -> tuple[Path, list[Entry], bool] | None:
    """Parse and validate the JSON input, returning its three values or None for bad input.

    Args:
        data: The raw bytes to parse.

    Returns:
        (root path, list of entries, whether old copies may be moved), or None if invalid.
    """
    try:
        obj = json.loads(data.decode("utf-8"))
    except (RecursionError, ValueError):
        return None
    if not (isinstance(obj, dict) and set(obj.keys()) == {"root", "notes", "set_aside"}):
        return None
    root_text = obj["root"]
    notes = obj["notes"]
    if not (isinstance(root_text, str) and root_text.startswith("/") and isinstance(notes, list)):
        return None
    if "\x00" in root_text or not isinstance(obj["set_aside"], bool):
        return None
    result_list: list[Entry] = []
    for note in notes:
        if not (
            isinstance(note, list) and len(note) == 4 and all(isinstance(i, str) for i in note)
        ):
            return None
        result_list.append(tuple(note))
    return (Path(root_text), result_list, obj["set_aside"])


def main(stdin: IO[bytes] | None = None, stdout: IO[str] | None = None) -> int:
    """Read the request and write the notes.

    The request is ``{"root": <text>, "notes": [[table, id, rel, text], ...], "set_aside":
    <bool>}``. When the vault holds copies that :func:`set_aside` would move, they are moved first
    if ``set_aside`` is true. If it is false nothing is written, and the refusal also has ``"old":
    <how many>``. Then :func:`write_notes` runs.

    Refuses to run as root (``os.geteuid() == 0``). At most :data:`MAX_INPUT_BYTES` are read; more,
    or anything not in that exact shape, is refused. ``os.umask(0o007)`` is set first. Prints one
    line: ``{"ok": true, "counts": {...}, "set_aside": <n>}`` and returns 0, or ``{"ok": false,
    "error": "<one of the fixed sentences>"}`` and returns 1. The fixed sentences are "Refusing to
    run as root.", "Bad input.", :data:`OLD_COPIES`, "The vault already has a different note, or a
    note could not be checked." (``MigrationError``) and "The disk refused a write." (``OSError``).
    No other exception is caught and no title, id or path is ever printed.

    Args:
        stdin: The request; None reads ``sys.stdin.buffer``.
        stdout: Where the line goes; None writes ``sys.stdout``.

    Returns:
        The exit status.
    """
    if os.geteuid() == 0:
        print(json.dumps({"ok": False, "error": "Refusing to run as root."}), file=stdout)
        return 1

    os.umask(0o007)

    if stdin is None:
        stdin = sys.stdin.buffer
    if stdout is None:
        stdout = sys.stdout

    data = stdin.read(MAX_INPUT_BYTES + 1)
    parsed = _request(data) if len(data) <= MAX_INPUT_BYTES else None
    if parsed is None:
        print(json.dumps({"ok": False, "error": "Bad input."}), file=stdout)
        return 1

    root, notes, may_move = parsed

    try:
        old = len(_old_copies(root, _batch(notes)))
        if old and not may_move:
            print(json.dumps({"ok": False, "error": OLD_COPIES, "old": old}), file=stdout)
            return 1
        moved = set_aside(root, notes)
        counts = write_notes(root, notes)
    except MigrationError:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": (
                        "The vault already has a different note, or a note could not be checked."
                    ),
                }
            ),
            file=stdout,
        )
        return 1
    except OSError:
        print(json.dumps({"ok": False, "error": "The disk refused a write."}), file=stdout)
        return 1

    print(json.dumps({"ok": True, "counts": counts, "set_aside": moved}), file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
