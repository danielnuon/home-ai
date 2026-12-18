"""Which vault classes changed since the last look (spec v2 section 7.3): the indexer's trigger.

The indexer (run by the ``aivault`` service) calls :func:`changed` every few seconds and runs
:func:`aiplatform.vault.scan.scan_class` only for the classes it returns, so a note edited in any
editor shows in Brain within 10 s without rescanning every class each time. Pure polling over
``os.walk``: no FSEvents dependency, nothing to install, works the same off the Mac. The scan
itself does every safety check; this module only reads names and ``lstat`` results. Queue tasks
wt1-wt2 write the bodies.
"""

import os
import stat
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir

Stamp = tuple[int, int, int]
"""``(note count, newest mtime in ns, total size in bytes)`` over one class's ``.md`` files."""
MAX_FILES = 50_000
"""Stop counting after this many notes (the scanner's own cap); the stamp still changes."""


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
    cls_path = class_dir(root, cls)
    if not cls_path.is_dir():
        return (0, 0, 0)

    count = 0
    newest_mtime = 0
    total_size = 0

    for dirpath, dirnames, filenames in os.walk(cls_path, followlinks=False):
        # Prune directories starting with '.'
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]

        for fname in filenames:
            if not fname.endswith(".md") or fname.startswith("."):
                continue

            if count >= MAX_FILES:
                break

            fpath = Path(dirpath) / fname
            try:
                st = os.lstat(fpath)
            except FileNotFoundError:
                continue

            if not stat.S_ISREG(st.st_mode):
                continue

            count += 1
            total_size += st.st_size
            newest_mtime = max(newest_mtime, st.st_mtime_ns)

    return (count, newest_mtime, total_size)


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
    changed_classes = []
    new_stamps: dict[DataClass, Stamp] = {}

    for cls in list(DataClass):
        new_stamps[cls] = stamp(root, cls)
        if previous.get(cls) != new_stamps[cls]:
            changed_classes.append(cls)

    return (changed_classes, new_stamps)
