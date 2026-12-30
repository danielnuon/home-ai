"""Tests for src/aiplatform/aivault/history.py scope filtering."""

import subprocess
from datetime import datetime

from aiplatform.aivault import history


def test_git_ls_files_scope(tmp_path):
    """Vault with notes in public, restricted dirs and excluded files.

    git ls-files names exactly the two allowed notes.
    """
    root = tmp_path / "vault"
    root.mkdir()

    # Create note files
    (root / "public" / "notes").mkdir(parents=True)
    (root / "public" / "notes" / "a.md").write_text("# A\n")
    (root / "restricted" / "notes").mkdir(parents=True)
    (root / "restricted" / "notes" / "b.md").write_text("# B\n")

    # Files that should be excluded
    (root / "stray.md").write_text("stray\n")
    (root / "public" / "wrong").mkdir(parents=True)
    (root / "public" / "wrong" / "c.md").write_text("wrong\n")

    # Symlink pointing outside the vault
    fake_target = tmp_path / "outside_vault_file.md"
    fake_target.write_text("not in vault\n")
    (root / "internal" / "notes").mkdir(parents=True)
    (root / "internal" / "notes" / "fake.md").symlink_to(fake_target)

    now = datetime(2025, 1, 15, 10, 30)
    result = history.snapshot(root, now)
    assert result is True

    # Run git ls-files
    git_dir = root / "_system" / "history.git"
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": "/var/empty",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_DIR": str(git_dir),
        "GIT_WORK_TREE": str(root),
    }
    ls_result = subprocess.run(
        [history.GIT, "ls-files"],
        env=env,
        cwd=root,
        capture_output=True,
        text=True,
    )
    files = set(ls_result.stdout.strip().split("\n"))
    assert files == {
        "public/notes/a.md",
        "restricted/notes/b.md",
    }
