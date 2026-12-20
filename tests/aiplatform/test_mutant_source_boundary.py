"""Tests for boundary checks on mutant source paths in run().

Every test uses a hand-constructed Mutant and synthetic files under tmp_path.
All paths and link targets stay inside or next to a repo subdirectory.
The subprocess.run call is replaced by a harmless mock; we assert zero calls
and that every source file and sibling remains unchanged.
"""

import importlib.util
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _make_repo(tmp_path: Path) -> Path:
    """Create a minimal repo with a source file."""
    repo = tmp_path / "repo"
    src = repo / "src"
    src.mkdir(parents=True)
    (src / "m.py").write_text("def f(a):\n    return a + 1\n")
    return repo


def _mock_cmd() -> list[str]:
    """Return a no-op test command."""
    return [sys.executable, "-c", "pass"]


def _make_mutant(path: str, source: str) -> mut.Mutant:
    """Build a Mutant with the given repo-relative path and source text."""
    return mut.Mutant(
        path=path,
        line=1,
        col=0,
        kind="const",
        before="1",
        after="2",
        source=source,
    )


def test_absolute_path_raises(tmp_path: Path) -> None:
    """Absolute path in mutant.path raises ValueError."""
    repo = _make_repo(tmp_path)
    # Create a real file under tmp_path (not under repo) and use its absolute name
    abs_file = tmp_path / "absolute_file.py"
    abs_file.write_text("x = 1\n")
    abs_path = str(abs_file.resolve())
    mutant = _make_mutant(abs_path, "x = 2\n")
    cmd = _mock_cmd()
    with patch("subprocess.run") as mock_run:
        with pytest.raises(ValueError):
            mut.run(repo, [mutant], cmd, timeout_s=5)
        mock_run.assert_not_called()
    # Verify file unchanged
    assert abs_file.read_text() == "x = 1\n"


def test_sibling_path_raises(tmp_path: Path) -> None:
    """Path containing ../ to escape the repo raises ValueError."""
    repo = _make_repo(tmp_path)
    # Create a sibling directory (sibling of repo, under tmp_path)
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    (sibling / "other.py").write_text("y = 3\n")
    mutant = _make_mutant("../sibling/other.py", "y = 4\n")
    cmd = _mock_cmd()
    with patch("subprocess.run") as mock_run:
        with pytest.raises(ValueError):
            mut.run(repo, [mutant], cmd, timeout_s=5)
        mock_run.assert_not_called()
    # Verify sibling file unchanged
    assert (sibling / "other.py").read_text() == "y = 3\n"


def test_symlink_leaf_raises(tmp_path: Path) -> None:
    """A symlink as the leaf file raises ValueError."""
    repo = _make_repo(tmp_path)
    # Create a real file under tmp_path and a symlink at the path passed to run
    real_file = tmp_path / "real.py"
    real_file.write_text("z = 5\n")
    link_file = repo / "src" / "link.py"
    link_file.symlink_to(real_file)
    mutant = _make_mutant("src/link.py", "z = 6\n")
    cmd = _mock_cmd()
    with patch("subprocess.run") as mock_run:
        with pytest.raises(ValueError):
            mut.run(repo, [mutant], cmd, timeout_s=5)
        mock_run.assert_not_called()
    # Verify real file unchanged
    assert real_file.read_text() == "z = 5\n"


def test_symlink_parent_raises(tmp_path: Path) -> None:
    """A symlink as a parent directory raises ValueError."""
    repo = _make_repo(tmp_path)
    # Create a real directory under tmp_path (outside repo)
    real_dir = tmp_path / "real_dir"
    real_dir.mkdir()
    (real_dir / "m.py").write_text("w = 7\n")
    # Create a symlink in the repo pointing to that directory
    link_dir = repo / "src" / "linked"
    link_dir.symlink_to(real_dir)
    mutant = _make_mutant("src/linked/m.py", "w = 8\n")
    cmd = _mock_cmd()
    with patch("subprocess.run") as mock_run:
        with pytest.raises(ValueError):
            mut.run(repo, [mutant], cmd, timeout_s=5)
        mock_run.assert_not_called()
    # Verify real file unchanged
    assert (real_dir / "m.py").read_text() == "w = 7\n"


def test_hardlink_file_raises(tmp_path: Path) -> None:
    """A file with a second hard link raises ValueError."""
    repo = _make_repo(tmp_path)
    # Create a file and a hard link to it, both under repo
    original = repo / "src" / "m.py"
    hardlink = repo / "src" / "m_hardlink.py"
    original.write_text("v = 9\n")
    os.link(str(original), str(hardlink))
    mutant = _make_mutant("src/m.py", "v = 10\n")
    cmd = _mock_cmd()
    with patch("subprocess.run") as mock_run:
        with pytest.raises(ValueError):
            mut.run(repo, [mutant], cmd, timeout_s=5)
        mock_run.assert_not_called()
    # Verify both files unchanged
    assert original.read_text() == "v = 9\n"
    assert hardlink.read_text() == "v = 9\n"
