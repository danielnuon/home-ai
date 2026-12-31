"""Safe write_file: protects unrelated files beside a work record."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import work_items as wi


def test_symlink_tmp_does_not_overwrite_unrelated(tmp_path: Path) -> None:
    """A symlink from .weekly.md.tmp to an unrelated file leaves that file unchanged."""
    unrelated = tmp_path / "unrelated.md"
    unrelated.write_text("UNRELATED CONTENT")
    weekly = tmp_path / "weekly.md"
    tmp = tmp_path / ".weekly.md.tmp"
    tmp.symlink_to(unrelated)
    wi.write_file(weekly, "new unicode text: é")
    assert unrelated.read_text() == "UNRELATED CONTENT"
    assert weekly.read_text() == "new unicode text: é"
    assert tmp.read_bytes() == b"UNRELATED CONTENT"


def test_hardlink_tmp_does_not_overwrite_unrelated(tmp_path: Path) -> None:
    """A hard link from .weekly.md.tmp to an unrelated file leaves that file unchanged."""
    unrelated = tmp_path / "unrelated.md"
    unrelated.write_text("UNRELATED CONTENT")
    weekly = tmp_path / "weekly.md"
    tmp = tmp_path / ".weekly.md.tmp"
    tmp.hardlink_to(unrelated)
    wi.write_file(weekly, "new unicode text: é")
    assert unrelated.read_text() == "UNRELATED CONTENT"
    assert weekly.read_text() == "new unicode text: é"
    assert tmp.samefile(unrelated)
    assert not tmp.is_symlink()


def test_unrelated_unchanged_and_weekly_is_regular(tmp_path: Path) -> None:
    """After write_file, unrelated content is unchanged and weekly.md is a regular file."""
    unrelated = tmp_path / "unrelated.md"
    unrelated.write_text("UNRELATED CONTENT")
    weekly = tmp_path / "weekly.md"
    tmp = tmp_path / ".weekly.md.tmp"
    tmp.symlink_to(unrelated)
    wi.write_file(weekly, "new unicode text: é")
    assert unrelated.read_text() == "UNRELATED CONTENT"
    assert weekly.is_file() and not weekly.is_symlink()
    assert tmp.is_symlink() and tmp.samefile(unrelated)


def test_preexisting_weekly_symlink_is_replaced(tmp_path: Path) -> None:
    """A pre-existing weekly.md symlink is replaced; its target remains unchanged."""
    target = tmp_path / "target.md"
    target.write_text("ORIGINAL TARGET")
    weekly = tmp_path / "weekly.md"
    weekly.symlink_to(target)
    wi.write_file(weekly, "new unicode text: é")
    assert target.read_text() == "ORIGINAL TARGET"
    assert weekly.is_file() and not weekly.is_symlink()
    assert weekly.read_text() == "new unicode text: é"


def test_no_preexisting_files_leaves_one_name_mode_0600(tmp_path: Path) -> None:
    """With no pre-existing files, write_file leaves only weekly.md with mode 0600."""
    weekly = tmp_path / "weekly.md"
    wi.write_file(weekly, "new unicode text: é")
    contents = os.listdir(tmp_path)
    assert contents == ["weekly.md"]
    assert oct(os.stat(weekly).st_mode & 0o777) == "0o600"
