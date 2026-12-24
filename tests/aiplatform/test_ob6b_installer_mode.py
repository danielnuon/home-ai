"""Tests for installer mode fix (ob6b)."""

import os
from pathlib import Path

INSTALLER_PATH = Path("scripts/install/install.sh")


def test_installer_is_executable():
    """scripts/install/install.sh is executable for owner, group and others."""
    mode = os.stat(INSTALLER_PATH).st_mode
    assert mode & 0o111 == 0o111, "install.sh must be executable for owner, group, and others"


def test_comment_lines_before_ensure_dir():
    """Check comment lines before ensure_dir /var/aiplatform/requests.

    The two lines before must be comments, each at most 100 characters.
    """
    lines = INSTALLER_PATH.read_text().splitlines()
    for i, line in enumerate(lines):
        if "ensure_dir /var/aiplatform/requests" in line:
            # The two lines before must be comments
            assert i >= 2, "Not enough lines before ensure_dir"
            prev1 = lines[i - 1]
            prev2 = lines[i - 2]
            assert prev1.strip().startswith("#"), f"Line before is not a comment: {prev1}"
            assert prev2.strip().startswith("#"), f"Two lines before is not a comment: {prev2}"
            assert len(prev1) <= 100, f"Comment line too long ({len(prev1)} chars): {prev1}"
            assert len(prev2) <= 100, f"Comment line too long ({len(prev2)} chars): {prev2}"
            return
    raise AssertionError("Could not find ensure_dir /var/aiplatform/requests line")
