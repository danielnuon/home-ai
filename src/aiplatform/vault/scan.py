"""Bringing one class's index up to date with its folder (spec v2 section 7.3).

The scanner never opens a note by path itself: every read goes through
:func:`aiplatform.vault.layout.open_note`, which refuses symlinks, hard links and hidden
names. It walks with ``os.walk(..., followlinks=False)``. Queue task vs1 writes the body.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    index already has ``rel`` with the same ``mtime``, count it ``unchanged``. Otherwise
    ``parse_note`` it: on success ``index.upsert(note, body, mtime)`` with ``body`` from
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
    _ = (root, cls, index, stat)
    _not_written("vs1-scan-class")
