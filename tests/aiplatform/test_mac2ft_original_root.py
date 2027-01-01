"""Tests for the coder's original-root handling with symlinks."""

import importlib
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_regular_copy(tmp_path: Path) -> None:
    """A normal originals directory copies one file with space and quote in name."""
    work, originals = tmp_path / "work", tmp_path / "originals"
    work.mkdir()
    originals.mkdir()
    (work / "src").mkdir()
    (work / "src" / "a b'c.py").write_text("content\n")
    command = lead.keep_originals(iter(["src/a b'c.py"]))
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(originals))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout.count("kept\n") == 1
    assert (originals / "src" / "a b'c.py").read_text() == "content\n"


def test_linked_root(tmp_path: Path) -> None:
    """A symlinked originals directory must not copy; target stays empty."""
    work, originals, target = tmp_path / "work", tmp_path / "originals", tmp_path / "target"
    work.mkdir()
    target.mkdir()
    originals.symlink_to(target)
    (work / "file.py").write_text("data\n")
    command = lead.keep_originals(iter(["file.py"]))
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(originals))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout == ""
    assert list(target.iterdir()) == []
