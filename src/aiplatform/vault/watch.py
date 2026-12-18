"""Which vault classes changed since the last look (spec v2 section 7.3): the indexer's trigger.

The indexer (run by the ``aivault`` service) calls :func:`changed` every few seconds and runs
:func:`aiplatform.vault.scan.scan_class` only for the classes it returns, so a note edited in any
editor shows in Brain within 10 s without rescanning every class each time. Pure polling over
``os.walk``: no FSEvents dependency, nothing to install, works the same off the Mac. The scan
itself does every safety check; this module only reads names and ``lstat`` results. Queue tasks
wt1-wt2 write the bodies.
"""

import os
from pathlib import Path
from typing import NoReturn

from aiplatform.tool_server.identity import DataClass

Stamp = tuple[int, int, int]
"""``(note count, newest mtime in ns, total size in bytes)`` over one class's ``.md`` files."""
MAX_FILES = 50_000
"""Stop counting after this many notes (the scanner's own cap); the stamp still changes."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def stamp(root: Path, cls: DataClass) -> Stamp:
    """The class folder's stamp, or ``(0, 0, 0)`` when the folder is missing or unreadable.

    Walk ``class_dir(root, cls)`` with ``os.walk(followlinks=False)``, pruning folder names that
    start with ``.``; count only regular files (``os.lstat``, ``stat.S_ISREG``) whose names end
    in ``.md`` and do not start with ``.``. A file that vanishes between listing and ``lstat`` is
    skipped. After :data:`MAX_FILES` notes, stop and return what was counted.

    Args:
        root: The vault root.
        cls: The class to stamp.

    Returns:
        ``(count, newest st_mtime_ns, sum of st_size)``.
    """
    _ = (root, cls, os)
    _not_written("wt1-vault-stamp")


def changed(
    root: Path, previous: dict[DataClass, Stamp]
) -> tuple[list[DataClass], dict[DataClass, Stamp]]:
    """The classes whose stamp differs from ``previous``, and the new stamps for every class.

    Every :class:`DataClass` member is stamped, in enum order. A class missing from
    ``previous`` counts as changed. The first list keeps enum order.

    Args:
        root: The vault root.
        previous: The stamps from the last call (empty on the first).

    Returns:
        ``(changed classes, new stamps)``.
    """
    _ = (root, previous)
    _not_written("wt1-vault-stamp")
