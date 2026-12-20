"""Publish a build export file with live build fields only (decision 230).

Writes a JSON file containing format version, commit SHA, live flag and per-page
area status.  Mock builds are silently skipped.
"""

import contextlib
import json
import re
import tempfile
from pathlib import Path

from control_center.build import BuildStatus

_COMMIT_RE = re.compile(r"^[0-9a-f]{40}\n?$")


def publish_build(path: Path, commit_file: Path, status: BuildStatus) -> None:
    """Write a build export file for live builds, skip for mock.

    For mock status (live=False) return without reading or writing anything.
    For live builds read the commit file, validate the SHA, and write a JSON
    export with format=1, commit, live=True and areas (path + status only).
    """
    if not status.live:
        return

    raw = commit_file.read_bytes()
    if len(raw) > 43:
        raw = raw[:43]
    text = raw.decode("utf-8")
    if not _COMMIT_RE.match(text):
        raise ValueError("invalid commit id")

    commit = text.rstrip("\n")

    areas = [{"path": a.path, "status": a.status} for a in status.areas]

    payload = {
        "format": 1,
        "commit": commit,
        "live": True,
        "areas": areas,
    }

    parent = path.parent
    if parent.is_symlink():
        raise ValueError("parent is a symlink")

    # Use NamedTemporaryFile with delete_on_close=False so we can
    # Path.replace it after the context manager exits.
    tmp = tempfile.NamedTemporaryFile(  # noqa: SIM115
        mode="w",
        dir=str(parent),
        suffix=".tmp",
        delete_on_close=False,
    )
    try:
        json.dump(payload, tmp)
        tmp.flush()
        tmp_path = Path(tmp.name)
        tmp_path.replace(path)
    except Exception:
        # On failed replace leave the previous bytes and remove the temp file.
        with contextlib.suppress(OSError):
            tmp_path.unlink(missing_ok=True)
        raise
