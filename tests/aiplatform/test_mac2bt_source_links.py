"""Tests for skipping symlink sources and linked ancestors in keep_originals."""

import importlib
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_skip_symlink_sources(tmp_path: Path) -> None:
    """Symlink sources and linked ancestors are not copied; regular files are."""
    work, kept, private = tmp_path / "work", tmp_path / "kept", tmp_path / "private"
    work.mkdir()
    kept.mkdir()
    private.mkdir()
    (private / "value").write_text("marker")
    (work / "normal.py").write_text("safe")
    (work / "link").symlink_to(private / "value")
    (work / "folder").symlink_to(private)
    command = lead.keep_originals(iter(["link", "folder/value", "normal.py"]))
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(kept))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout.splitlines() == ["kept"]
    assert (kept / "normal.py").read_text() == "safe"
    assert not (kept / "link").exists()
    assert not (kept / "folder").exists()
