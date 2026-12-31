"""Tests for repo_map: rejecting foreign file aliases (symlinks and hard links)."""

import os
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import repo_map  # noqa: E402


def _write_file(path: Path, content: str) -> Path:
    """Write *content* to *path*, creating parent dirs as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


class TestSymlinkOutsideRoot:
    """Symlink to a file outside root must be skipped."""

    def test_symlink_to_outside_file_is_skipped(self, tmp_path: Path) -> None:
        """A symlink inside pkg pointing outside root must not appear in the map."""
        root = tmp_path / "root"
        root.mkdir()
        pkg = root / "pkg"
        pkg.mkdir()

        good = pkg / "good.py"
        _write_file(good, "def clean():\n    pass\n")

        outside = tmp_path / "outside.py"
        _write_file(outside, "def sentinel():\n    pass\n")

        link = pkg / "link.py"
        link.symlink_to(outside)

        result = repo_map.repo_map(root, ["pkg"])

        assert "clean" in result
        assert "sentinel" not in result
        assert "## pkg/link.py" not in result

    def test_symlink_to_outside_file_os_link(self, tmp_path: Path) -> None:
        """An os.link (hard link) inside pkg pointing outside root must not appear."""
        root = tmp_path / "root"
        root.mkdir()
        pkg = root / "pkg"
        pkg.mkdir()

        good = pkg / "good.py"
        _write_file(good, "def clean():\n    pass\n")

        outside = tmp_path / "outside.py"
        _write_file(outside, "def sentinel():\n    pass\n")

        link = pkg / "link.py"
        os.link(outside, link)

        result = repo_map.repo_map(root, ["pkg"])

        assert "clean" in result
        assert "sentinel" not in result
        assert "## pkg/link.py" not in result

    def test_nested_dir_symlink_not_followed(self, tmp_path: Path) -> None:
        """A symlink to a directory inside pkg must not be followed."""
        root = tmp_path / "root"
        root.mkdir()
        pkg = root / "pkg"
        pkg.mkdir()

        good = pkg / "good.py"
        _write_file(good, "def clean():\n    pass\n")

        outside_dir = tmp_path / "outside_dir"
        outside_dir.mkdir()
        _write_file(outside_dir / "nested.py", "def nested():\n    pass\n")

        link_dir = pkg / "linked_dir"
        link_dir.symlink_to(outside_dir)

        result = repo_map.repo_map(root, ["pkg"])

        assert "clean" in result
        assert "nested" not in result
        assert "## pkg/linked_dir" not in result
        assert "## pkg/linked_dir/nested.py" not in result
