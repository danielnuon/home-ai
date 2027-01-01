"""Edge cases for write_file: symlinks, surrogates, and directory targets."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import work_items as wi


def test_write_to_symlinked_path_raises(tmp_path: Path) -> None:
    """Writing to linked/weekly.md must raise OSError and leave reports empty."""
    reports = tmp_path / "reports"
    reports.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(reports)
    weekly = linked / "weekly.md"
    with pytest.raises(OSError):
        wi.write_file(weekly, "content")
    # reports directory must still be empty
    assert list(reports.iterdir()) == []


def test_write_surrogate_preserves_original(tmp_path: Path) -> None:
    """Write with unpaired surrogate raises UnicodeEncodeError; original bytes preserved."""
    f = tmp_path / "data.txt"
    f.write_bytes(b"untouched")
    bad_text = "hello" + chr(0xD800) + "world"
    with pytest.raises(UnicodeEncodeError):
        wi.write_file(f, bad_text)
    assert f.read_bytes() == b"untouched"
    # no other directory entries in own tmp_path
    entries = list(tmp_path.iterdir())
    assert len(entries) == 1
    assert entries[0].name == "data.txt"


def test_write_to_directory_raises_no_tmp(tmp_path: Path) -> None:
    """A directory with target name should not be replaced; raise OSError; no temp file."""
    d = tmp_path / "target_dir"
    d.mkdir()
    with pytest.raises(OSError):
        wi.write_file(d, "content")
    # directory must still exist
    assert d.is_dir()
    # no temp file left behind
    tmp = tmp_path / ".target_dir.tmp"
    assert not tmp.exists()
