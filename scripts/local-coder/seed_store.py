"""Adds one line to the known-bug results file, or fails without leaving half a line.

The file feeds the quality brake, so a line that went somewhere else, or half a line that spoils
the next one, must never pass as a saved result. The queue writes from one process, under its own
lock, so no lock is taken here.
"""

import os
import stat
from pathlib import Path

_FLAGS = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def _check_file(fd: int) -> int:
    """The size of an open results file; an OSError when it is not a plain file of its own."""
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
        raise OSError("the results file is not a plain file of the queue's own")
    return info.st_size


def _write_all(fd: int, data: bytes, size: int) -> None:
    """Write every byte, or cut the file back to ``size`` and raise an OSError."""
    try:
        while data:
            written = os.write(fd, data)
            if written <= 0:
                raise OSError("the results file took nothing")
            data = data[written:]
        os.fsync(fd)
    except OSError:
        os.ftruncate(fd, size)
        raise


def append_line(path: Path, line: str) -> None:
    """Add ``line`` to the end of ``path``, all of it or none of it.

    The file is made with mode 600 when it is missing. A last line that a crash cut short is
    closed first, so it can't swallow the new one.

    Args:
        path: The results file. Not a link, a folder or a file with a second name.
        line: The text to add, ending with a newline.

    Raises:
        OSError: The file is not a plain file of the queue's own, or could not be written in
            full. What was written of the line is taken out again as far as possible.
    """
    fd = os.open(path, _FLAGS, 0o600)
    try:
        size = _check_file(fd)
        data = line.encode()
        if size and os.pread(fd, 1, size - 1) != b"\n":
            data = b"\n" + data
        _write_all(fd, data, size)
    finally:
        os.close(fd)
