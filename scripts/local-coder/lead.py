"""Hand a failed attempt's files to the next attempt, as something to look at and not to trust.

A retry used to start from nothing, without a word about what went wrong, and passed 45% of the
time. Published tests of coding agents found that a fresh start which may look at the interrupted
work does better than one that can't (arXiv 2608.03222, 71.8% against 66.8%). So the files are
put beside the clone, never in it, and the agent decides.

The files are read from the git folder kept outside the agent's reach and unpacked only inside
the next sandbox.
"""

import io
import subprocess
import tarfile
from collections.abc import Iterable
from pathlib import Path

FOLDER = "/tmp/previous"
"""Where the next sandbox finds the files."""

MAX_BYTES = 1_000_000
"""More than this in all and nothing is kept: such a patch went wrong anyway."""

UNPACK = f"mkdir -p {FOLDER} && tar -xf - -C {FOLDER}"


def lead_file(task_dir: Path, base_sha: str) -> Path:
    """The kept files of the run in ``task_dir``; the name ties them to the commit they fit."""
    return task_dir / f"lead-{base_sha}.tar"


def _git(repo: Path, *args: str) -> bytes:
    """What a git command prints in ``repo``."""
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def _staged(repo: Path, path: str) -> str | None:
    """The staged blob of ``path``; None when it is deleted or not a regular file."""
    entry = _git(repo, "ls-files", "--stage", "-z", "--", f":(literal){path}")
    return entry.split()[1].decode() if entry.startswith(b"100") else None


def keep(repo: Path, paths: Iterable[str], target: Path) -> bool:
    """Write the staged files ``paths`` of ``repo`` to the archive ``target``.

    Args:
        repo: The kept git folder, with the run's files staged.
        paths: The files the run changed and was allowed to change.
        target: The archive to write.

    Returns:
        True when the archive was written; False when there is nothing to keep, or too much.
    """
    blobs = [(path, sha) for path in paths if (sha := _staged(repo, path)) is not None]
    # Asked before anything is read: the agent decides how big its files are.
    if not blobs or sum(int(_git(repo, "cat-file", "-s", sha)) for _, sha in blobs) > MAX_BYTES:
        return False
    files = [(path, _git(repo, "cat-file", "blob", sha)) for path, sha in blobs]
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for path, data in files:
            member = tarfile.TarInfo(path)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    target.write_bytes(buffer.getvalue())
    return True


def give(container: str, archive: Path) -> bool:
    """Unpack ``archive`` in the running sandbox; True when the agent can read the files."""
    if not container or not archive.is_file():
        return False
    try:
        done = subprocess.run(
            ["docker", "exec", "-i", container, "sh", "-c", UNPACK],
            input=archive.read_bytes(),
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False  # the attempt then starts from nothing, as it always did
    return done.returncode == 0
