"""Bringing one class's index up to date with its folder (spec v2 section 7.3).

The scanner never opens a note by path itself: every read goes through
:func:`aiplatform.vault.layout.open_note`, which refuses symlinks, hard links and hidden
names. It walks with ``os.walk(..., followlinks=False)``. Queue task vs1 writes the body.
"""

import hashlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import notes
from aiplatform.vault.index import Index
from aiplatform.vault.layout import VaultPathError, class_dir, open_note
from aiplatform.vault.notes import NoteError, parse_note, split_front_matter

MAX_NOTES = 50_000


@dataclass(frozen=True)
class ScanReport:
    """What one scan did."""

    indexed: int = 0
    unchanged: int = 0
    removed: int = 0
    problems: int = 0
    skipped: int = 0
    """Files refused by ``open_note`` (symlinks, hard links, hidden or odd names) or not ``.md``."""


class _Scanner:
    """Stateful scanner for one class."""

    def __init__(
        self,
        cls: DataClass,
        index: Index,
        existing: dict[str, tuple[float, str]],
        stat: Callable[[int], os.stat_result],
    ) -> None:
        self.cls = cls
        self.index = index
        self.existing = existing
        self.stat = stat
        self._indexed = 0
        self._unchanged = 0
        self._removed = 0
        self._problems = 0
        self._skipped = 0
        self._seen: set[str] = set()
        self._notes_read = 0

    def _process(self, fd: int, rel: str) -> None:
        """Process one note: read, check mtime and digest, parse, upsert or record problem."""
        # Read only the checked descriptor. One extra byte distinguishes an
        # exact-limit note from a prefix that must never enter the index.
        data = bytearray()
        try:
            while len(data) <= notes.MAX_NOTE_BYTES:
                chunk = os.read(fd, notes.MAX_NOTE_BYTES + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            mtime = self.stat(fd).st_mtime
        except OSError:
            self._skipped += 1
            return
        if len(data) > notes.MAX_NOTE_BYTES:
            self.index.problem(rel, "text exceeds MAX_NOTE_BYTES")
            self._problems += 1
            return
        digest = hashlib.sha256(data).hexdigest()
        if rel in self.existing and self.existing[rel] == (mtime, digest):
            self._unchanged += 1
            return
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            self.index.problem(rel, "not UTF-8")
            self._problems += 1
            return
        try:
            _, body, _ = split_front_matter(text)
            note = parse_note(text, rel=rel, cls=self.cls)
            self.index.upsert(note, body, mtime, digest)
            self._indexed += 1
        except NoteError as err:
            self.index.problem(rel, str(err))
            self._problems += 1

    def walk(self, root: Path) -> ScanReport:
        """Walk the class directory and index notes."""
        class_path = class_dir(root, self.cls)
        for dirpath, dirnames, filenames in os.walk(class_path, followlinks=False):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fname in filenames:
                if not fname.endswith(".md"):
                    self._skipped += 1
                    continue
                rel = os.path.relpath(os.path.join(dirpath, fname), class_path)
                rel = rel.replace(os.sep, "/")
                # Seen even past the cap, so a note we did not read stays in the index.
                self._seen.add(rel)
                if self._notes_read >= MAX_NOTES:
                    self._skipped += 1
                    continue
                self._notes_read += 1
                try:
                    fd = open_note(root, self.cls, rel)
                except (VaultPathError, OSError):
                    self._skipped += 1
                    continue
                try:
                    self._process(fd, rel)
                finally:
                    os.close(fd)
        for rel in self.existing:
            if rel not in self._seen:
                self.index.remove(rel)
                self._removed += 1
        return ScanReport(
            indexed=self._indexed,
            unchanged=self._unchanged,
            removed=self._removed,
            problems=self._problems,
            skipped=self._skipped,
        )


def scan_class(
    root: Path,
    cls: DataClass,
    index: Index,
    *,
    stat: Callable[[int], os.stat_result] = os.fstat,
) -> ScanReport:
    """Index new and changed notes of one class, drop vanished ones, record parse problems.

    Walk ``class_dir(root, cls)`` with ``os.walk(followlinks=False)``, pruning names that start
    with ``.``; only files ending in ``.md`` count (others add to ``skipped``). For each, build
    ``rel`` (POSIX, relative to the class folder) and open it with
    ``open_note(root, cls, rel)``; a ``VaultPathError`` or ``OSError`` adds to ``skipped``.
    Read the descriptor (close it in ``finally``), decode UTF-8 (errors: the note is a
    problem, message ``"not UTF-8"``), and take its mtime from ``stat(fd).st_mtime``. If the
    index already has ``rel`` with the same ``mtime`` and ``digest``, count it
    ``unchanged``. Otherwise ``parse_note`` it: on success ``index.upsert(note, body, mtime)``
    with ``body`` from
    ``split_front_matter``; on ``NoteError`` ``index.problem(rel, str(err))``. After the walk,
    ``index.remove`` every indexed ``rel`` not seen (``removed``). Stop reading new notes
    after :data:`MAX_NOTES` (the rest count as ``skipped``).

    Args:
        root: The vault root.
        cls: The class to scan.
        index: That class's index (migrated).
        stat: ``os.fstat``; tests pass a stub.

    Returns:
        The counts.
    """
    existing = {
        row[0]: (row[1], row[2])
        for row in index.conn.execute("SELECT rel, mtime, digest FROM notes").fetchall()
    }
    return _Scanner(cls, index, existing, stat).walk(root)
