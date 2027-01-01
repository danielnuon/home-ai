"""Scan main in the sandbox and export the result."""

import os
import re
import shutil
import stat as stat_module
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

REPO_NAME = "home-ai"
START_HOUR = 2
END_HOUR = 5
MAX_BYTES = 5_000_000

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def due(last: str, now: datetime) -> bool:
    """Return True when now hour is in [START_HOUR, END_HOUR) and date differs from last."""
    if START_HOUR <= now.hour < END_HOUR:
        return now.date().isoformat() != last
    return False


def _validate_scan_file(scan_file: Path) -> None:
    """Raise RuntimeError if *scan_file* is not a valid scan output."""
    st = os.lstat(scan_file)
    if not stat_module.S_ISREG(st.st_mode):
        raise RuntimeError("not a regular file")
    if st.st_nlink != 1:
        raise RuntimeError("link count > 1")
    if st.st_size > MAX_BYTES:
        raise RuntimeError("file too large")


def scan(
    check_dir: Path,
    source: Path,
    sha: str,
    contained: Callable[[Path, str], tuple[bool, str]],
    git: Callable[[list[str]], int],
) -> bytes:
    """Clone *source* at *sha*, run the contained scan, and return its bytes."""
    if not _SHA_RE.match(sha):
        raise RuntimeError("bad sha")
    try:
        if check_dir.exists():
            shutil.rmtree(check_dir)
        check_dir.mkdir(parents=True)

        clone_cmd = [
            "git",
            "clone",
            "-q",
            "--no-hardlinks",
            "--no-checkout",
            str(source),
            str(check_dir / "repo"),
        ]
        if git(clone_cmd):
            raise RuntimeError("clone failed")

        checkout_cmd = [
            "git",
            "-C",
            str(check_dir / "repo"),
            "checkout",
            "-q",
            "--detach",
            sha,
        ]
        if git(checkout_cmd):
            raise RuntimeError("checkout failed")

        cmd = (
            f"python -m aiplatform.jobs.scan_cli "
            f"--root /work --repo {REPO_NAME} "
            f"--commit {sha} --out /work/.scan.jsonl"
        )
        ok, why = contained(check_dir, cmd)
        if not ok:
            raise RuntimeError(why)

        scan_file = check_dir / "repo" / ".scan.jsonl"
        _validate_scan_file(scan_file)

        fd = os.open(scan_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            with os.fdopen(fd, "rb") as f:
                return f.read()
        except BaseException:
            os.close(fd)
            raise
    finally:
        if check_dir.exists():
            shutil.rmtree(check_dir)


def publish(data: bytes, export_dir: Path) -> None:
    """Write *data* atomically to *export_dir*/scans/home-ai.jsonl with mode 0o640."""
    scans_dir = export_dir / "scans"
    if not scans_dir.exists():
        scans_dir.mkdir(mode=0o750, parents=True)
    dest = scans_dir / "home-ai.jsonl"
    fd, tmp_path = tempfile.mkstemp(dir=scans_dir, suffix=".tmp")
    try:
        os.write(fd, data)
        os.fchmod(fd, 0o640)
        os.close(fd)
        os.replace(tmp_path, dest)
    except BaseException:
        os.close(fd)
        os.unlink(tmp_path)
        raise
