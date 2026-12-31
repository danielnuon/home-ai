"""Package-boundary tests for repo_map: symlink refusal and normal operation.

Verifies that repo_map raises ValueError when a package is a directory
symlink or is reached through a directory symlink, while accepting
normal packages.  Also exercises absolute-path and lexical-traversal
rejection.
"""

import sys
from pathlib import Path

import pytest

# Import the module under test via sys.path adjustment.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import repo_map


def _write_dummy_py(path: Path) -> None:
    """Write a minimal Python file with a top-level function at *path*."""
    path.write_text("def helper():\n    pass\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Normal package (succeeds)
# ---------------------------------------------------------------------------


def test_normal_package(tmp_path: Path) -> None:
    """A normal package with matching names succeeds."""
    release = tmp_path / "release"
    release.mkdir()
    pkg = release / "pkg"
    pkg.mkdir()
    _write_dummy_py(pkg / "mod.py")

    result = repo_map.repo_map(release, ["pkg"])
    assert "## pkg/mod.py" in result


# ---------------------------------------------------------------------------
# Symlink as package (refused)
# ---------------------------------------------------------------------------


def test_symlink_as_package(tmp_path: Path) -> None:
    """A package that is a directory symlink to other must raise ValueError."""
    release = tmp_path / "release"
    release.mkdir()
    other = release / "other"
    other.mkdir()
    _write_dummy_py(other / "mod.py")

    link = release / "link"
    link.symlink_to(other, target_is_directory=True)

    with pytest.raises(ValueError):
        repo_map.repo_map(release, ["link"])


def test_package_reached_through_symlink(tmp_path: Path) -> None:
    """A package reached through a directory symlink must raise ValueError."""
    release = tmp_path / "release"
    release.mkdir()
    other = release / "other"
    other.mkdir()
    pkg = other / "pkg"
    pkg.mkdir()
    _write_dummy_py(pkg / "mod.py")

    link = release / "link"
    link.symlink_to(other, target_is_directory=True)

    with pytest.raises(ValueError):
        repo_map.repo_map(release, ["link/pkg"])


# ---------------------------------------------------------------------------
# Absolute-path refusal
# ---------------------------------------------------------------------------


def test_absolute_path_refused(tmp_path: Path) -> None:
    """An absolute package path must raise ValueError."""
    with pytest.raises(ValueError):
        repo_map.repo_map(tmp_path, ["/etc/passwd"])


def test_absolute_path_via_tmp(tmp_path: Path) -> None:
    """A real absolute path on disk must also raise ValueError."""
    with pytest.raises(ValueError):
        repo_map.repo_map(tmp_path, [str(tmp_path)])


# ---------------------------------------------------------------------------
# Lexical traversal refusal
# ---------------------------------------------------------------------------


def test_lexical_traversal_refused(tmp_path: Path) -> None:
    """A package path containing '..' (lexical traversal) must raise ValueError."""
    with pytest.raises(ValueError):
        repo_map.repo_map(tmp_path, ["../etc"])
