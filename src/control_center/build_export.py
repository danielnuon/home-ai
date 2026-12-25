"""Publish a build export file with live build fields only (decision 230).

Writes a JSON file containing format version, commit SHA, live flag and per-page
area status.  Mock builds are silently skipped.
"""

import json
import re
import tempfile
from pathlib import Path

from control_center.build import BuildStatus

_COMMIT_RE = re.compile(rb"[0-9a-f]{40}\n?")


def publish_build(path: Path, commit_file: Path, status: BuildStatus) -> None:
    """Write a build export file for live builds, skip for mock.

    For mock status (live=False) return without reading or writing anything.
    For live builds read the commit file, validate the SHA, and write a JSON
    export with format=1, commit, live=True and areas (path + status only).
    """
    if not status.live:
        return

    with commit_file.open("rb") as stream:
        raw = stream.read(43)
    if not _COMMIT_RE.fullmatch(raw):
        raise ValueError("invalid commit id")

    commit = raw.rstrip(b"\n").decode("ascii")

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

    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=parent, suffix=".tmp", delete_on_close=False
    ) as staged:
        json.dump(payload, staged)
        staged.close()
        # Make the export readable by other users (e.g. release check runs as Owner)
        Path(staged.name).chmod(0o644)
        Path(staged.name).replace(path)
