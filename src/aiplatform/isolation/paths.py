"""Where the container-facing folders live, and how a path is held inside one (spec 5.5, 10.4).

Containers may see only two host folders, ``work/`` and ``cache/`` (10.5). On a Mac with the
working drive they are ``/Volumes/Data/work`` and ``/Volumes/Data/cache``. The Mac starts without
that drive (decision 210), so until one is connected they live on the internal SSD under
``/var/aiplatform/data`` (decision 215). Every other part of Phase 3 takes the root from here, so
moving to the drive later is one setting and a re-render of the Colima config.
"""

import os
from dataclasses import dataclass
from pathlib import Path

DRIVE_ROOT = Path("/Volumes/Data")
INTERNAL_ROOT = Path("/var/aiplatform/data")
SCRATCH_DIRNAME = ".scratch"


class PathEscapeError(PermissionError):
    """A path leaves the folder it must stay in (``..``, an absolute path, a symlink or a mount)."""


@dataclass(frozen=True)
class DataRoot:
    """The folder that holds ``work/`` and ``cache/``."""

    root: Path

    @property
    def work(self) -> Path:
        """Repositories, worktrees, idea workspaces and per-task scratch."""
        return self.root / "work"

    @property
    def cache(self) -> Path:
        """Package and build caches."""
        return self.root / "cache"

    @property
    def scratch(self) -> Path:
        """Per-task folders for personal-data jobs (10.5)."""
        return self.work / SCRATCH_DIRNAME

    def allowed_mount_roots(self) -> tuple[Path, Path]:
        """The only host folders a container mount may come from."""
        return (self.work, self.cache)


def choose_data_root(*, drive: Path = DRIVE_ROOT, internal: Path = INTERNAL_ROOT) -> DataRoot:
    """The working drive when its ``work`` folder exists, otherwise the internal fallback."""
    return DataRoot(drive if (drive / "work").is_dir() else internal)


def contain(base: Path, candidate: str | Path) -> Path:
    """Resolve ``candidate`` against ``base`` and prove the result stays inside ``base``.

    The path is canonicalized with ``realpath`` so ``..`` and symlinks are followed before the
    check, and every existing component is checked to be on the same device as ``base``, so a
    mount point placed inside the folder cannot lead out of it (10.4).

    Args:
        base: The folder the path must stay in; it must exist.
        candidate: A path relative to ``base``, or an absolute path that should be inside it.

    Returns:
        The canonical path, which may not exist yet.

    Raises:
        PathEscapeError: The path, after resolution, is outside ``base`` or crosses a mount.
    """
    real_base = Path(os.path.realpath(base))
    raw = Path(candidate)
    if "\x00" in str(candidate):
        msg = "path contains a NUL byte"
        raise PathEscapeError(msg)
    joined = raw if raw.is_absolute() else real_base / raw
    resolved = Path(os.path.realpath(joined))
    if resolved != real_base and real_base not in resolved.parents:
        msg = f"{candidate} resolves outside {base}"
        raise PathEscapeError(msg)
    base_dev = real_base.stat().st_dev
    probe = resolved
    while probe != real_base:
        if probe.exists() and probe.stat().st_dev != base_dev:
            msg = f"{candidate} crosses a mount inside {base}"
            raise PathEscapeError(msg)
        probe = probe.parent
    return resolved


def inside_any(path: str | Path, roots: tuple[Path, ...]) -> bool:
    """True when ``path`` canonicalizes to a place inside one of ``roots``."""
    for root in roots:
        try:
            contain(root, path)
        except (PathEscapeError, FileNotFoundError):
            continue
        return True
    return False
