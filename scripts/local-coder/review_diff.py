"""Write a branch's diff into the task clone so a review can read what changed.

The review sandbox has no git, so the host writes the diff file before the agent starts.
This module provides the single entry point for that operation.
"""

import re
import subprocess
from pathlib import Path

import review_job

_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


def write_change(repo: Path, base: str, sha: str) -> None:
    """Write the diff between *base* and *sha* into the task clone.

    Args:
        repo: Path to the repository directory.
        base: The commit the reviewed change starts from (full 40-hex-char id).
        sha: The reviewed commit (full 40-hex-char id).

    Raises:
        ValueError: If *base* or *sha* do not match a full 40-character hex commit id.
    """
    if not _COMMIT_RE.fullmatch(base) or not _COMMIT_RE.fullmatch(sha):
        raise ValueError("a review needs two full commit ids")

    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            f"--output={repo.resolve() / review_job.DIFF_PATH}",
            base,
            sha,
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
