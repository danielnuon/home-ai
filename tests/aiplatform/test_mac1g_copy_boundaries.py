"""Tests for the coder's copy-boundaries: filtering bad paths and symlink handling."""

import importlib
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_bad_paths_return_empty() -> None:
    """Bad paths must produce an empty command."""
    paths = ["", ".", "..", "../other", "src/../q", "/absolute", "a//b", "a/./b", "foo/"]
    command = lead.keep_originals(iter(paths))
    assert command == ""


def test_symlink_and_traversal_filtered(tmp_path: Path) -> None:
    """Only ordinary files are kept; symlinks and traversal paths are skipped."""
    work, kept = tmp_path / "work", tmp_path / "kept"
    private = tmp_path / "private"
    work.mkdir(parents=True)
    kept.mkdir(parents=True)
    private.mkdir()
    (private / "value").write_text("secret\n")
    (work / "link").symlink_to(private / "value")
    (work / "folder").symlink_to(private)
    (work / "normal.py").write_text("hello\n")
    command = lead.keep_originals(iter(["link", "folder/value", "normal.py"]))
    assert command == ""


def test_destination_symlink(tmp_path: Path) -> None:
    """A destination symlink should not cause copies into unrelated folders."""
    work, kept = tmp_path / "work", tmp_path / "kept"
    target = tmp_path / "target"
    work.mkdir(parents=True)
    kept.mkdir(parents=True)
    target.mkdir()
    (work / "normal.py").write_text("hello\n")
    (kept / "destination").symlink_to(target)
    (work / "destination").mkdir()
    (work / "destination" / "a.py").write_text("bad\n")
    command = lead.keep_originals(iter(["normal.py", "destination/a.py"]))
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(kept))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout.count("kept\n") == 1
    assert (kept / "normal.py").read_text() == "hello\n"
    assert not (target / "a.py").exists()
