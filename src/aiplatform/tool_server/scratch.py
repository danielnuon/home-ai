"""Per-task scratch folders for personal-data jobs (spec 10.5).

Personal documents and databases are never mounted into a container. For ``docs.intake`` and
``analysis.run`` the tool server copies exactly the needed files into a fresh folder under
``work/.scratch/<task>/``, runs the container on that folder only, reads the result, and deletes
the folder, whatever happened. A folder left by a crash is removed by ``sweep`` at start-up.
"""

import os
import secrets
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from aiplatform.isolation.paths import PathEscapeError, contain

MAX_RESULT_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class Scratch:
    """A task's scratch folder: ``in/`` holds the copies, ``out/`` the container's results."""

    path: Path

    @property
    def inputs(self) -> Path:
        """Copied inputs, mounted read-only."""
        return self.path / "in"

    @property
    def outputs(self) -> Path:
        """Where the container writes its results."""
        return self.path / "out"

    def read_output(self, name: str) -> bytes:
        """One result file, held inside ``out/`` and capped in size.

        Args:
            name: The file's name inside ``out/``.

        Returns:
            Its bytes.

        Raises:
            PathEscapeError: The name leads outside ``out/``, or is a link or not a regular file.
            ValueError: The file is larger than ``MAX_RESULT_BYTES``.
        """
        target = self.outputs / name
        if target.is_symlink():
            msg = f"{name} is a link; results must be regular files"
            raise PathEscapeError(msg)
        target = contain(self.outputs, name)
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode):
            msg = f"{name} is not a regular file"
            raise PathEscapeError(msg)
        if info.st_size > MAX_RESULT_BYTES:
            msg = f"{name} is larger than {MAX_RESULT_BYTES} bytes"
            raise ValueError(msg)
        return target.read_bytes()


def _copy_in(source: Path, dest_dir: Path) -> None:
    info = source.lstat()
    if not stat.S_ISREG(info.st_mode):
        msg = f"{source} is not a regular file (links and folders are never copied)"
        raise PathEscapeError(msg)
    shutil.copyfile(source, dest_dir / source.name, follow_symlinks=False)


class ScratchArea:
    """Creates, fills and deletes scratch folders under ``work/.scratch``."""

    def __init__(self, root: Path) -> None:
        """Use ``root`` (``<data root>/work/.scratch``) for the folders."""
        self.root = root

    @contextmanager
    def for_task(self, task: str, files: list[Path]) -> Iterator[Scratch]:
        """A scratch folder holding copies of exactly ``files``, deleted on exit.

        Args:
            task: The task ID, used in the folder name.
            files: The files to copy; each must be a regular file, not a link.

        Yields:
            Scratch: The scratch folder.
        """
        self.root.mkdir(mode=0o2770, parents=True, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in task)[:64]
        folder = self.root / f"{safe}-{secrets.token_hex(4)}"
        folder.mkdir(mode=0o2770)
        scratch = Scratch(folder)
        try:
            scratch.inputs.mkdir(mode=0o2750)
            scratch.outputs.mkdir(mode=0o2770)
            for source in files:
                _copy_in(source, scratch.inputs)
            yield scratch
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def sweep(self) -> list[str]:
        """Delete every scratch folder left behind; returns their names."""
        if not self.root.is_dir():
            return []
        removed = []
        for entry in os.scandir(self.root):
            if entry.is_symlink():
                Path(entry.path).unlink()
            elif entry.is_dir():
                shutil.rmtree(entry.path, ignore_errors=True)
            else:
                Path(entry.path).unlink()
            removed.append(entry.name)
        return removed
