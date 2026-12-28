"""Which vault classes changed since the last look (spec v2 section 7.3): the indexer's trigger.

The indexer (run by the ``aivault`` service) calls :func:`changed` every few seconds and runs
:func:`aiplatform.vault.scan.scan_class` only for the classes it returns, so a note edited in any
editor shows in Brain within 10 s without rescanning every class each time. Pure polling over
``os.walk``: no FSEvents dependency, nothing to install, works the same off the Mac. The scan
itself does every safety check; this module only reads names and ``lstat`` results.
"""

import os
import stat
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir

Stamp = tuple[int, int, int]
"""``(note count, newest timestamp in ns, total size in bytes)`` over one class's ``.md`` files."""
MAX_FILES = 50_000
"""Stop counting after this many notes (the scanner's own cap); the stamp still changes."""


def stamp(root: Path, cls: DataClass) -> Stamp:
    """The class folder's stamp, or ``(0, 0, 0)`` when the folder is missing or unreadable.

    Walk ``class_dir(root, cls)`` with ``os.walk(followlinks=False)``, pruning folder names that
    start with ``.``; count only regular files (``os.lstat``, ``stat.S_ISREG``) whose names end
    in ``.md`` and do not start with ``.``. A file that vanishes or can't be read between listing
    and ``lstat`` is skipped. The newest timestamp also takes each walked folder's own
    ``max(st_mtime_ns, st_ctime_ns)``, so a rename (same count, size and file mtime) still
    changes the stamp. After :data:`MAX_FILES` notes, stop and return what was counted.

    Args:
        root: The vault root.
        cls: The class to stamp.

    Returns:
        ``(count, newest max(st_mtime_ns, st_ctime_ns) of notes and folders, sum of st_size)``.
    """
    top = class_dir(root, cls)
    if not top.is_dir():
        return (0, 0, 0)
    count = newest = total = 0
    for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        try:
            dir_info = os.lstat(dirpath)
            newest = max(newest, dir_info.st_mtime_ns, dir_info.st_ctime_ns)
        except OSError:
            continue
        for name in filenames:
            if not name.endswith(".md") or name.startswith("."):
                continue
            try:
                info = os.lstat(os.path.join(dirpath, name))
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            count += 1
            total += info.st_size
            newest = max(newest, info.st_mtime_ns, info.st_ctime_ns)
            if count >= MAX_FILES:
                return (count, newest, total)
    return (count, newest, total)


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
    new = {cls: stamp(root, cls) for cls in DataClass}
    return [cls for cls in DataClass if previous.get(cls) != new[cls]], new
