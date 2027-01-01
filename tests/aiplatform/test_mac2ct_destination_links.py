"""Tests for the coder's refusal to overwrite existing or linked originals."""

import importlib
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_keep_originals_refuses_overwrite(tmp_path: Path) -> None:
    """Refuses to overwrite existing or linked originals in a sandbox."""
    work, kept, private = (
        tmp_path / "work",
        tmp_path / "kept",
        tmp_path / "private",
    )
    work.mkdir()
    kept.mkdir()
    private.mkdir()
    (work / "normal.py").write_text("safe")
    (work / "dest").mkdir()
    (work / "dest" / "a.py").write_text("new")
    (work / "overwrite.py").write_text("new")
    (work / "leaf.py").write_text("new")
    (private / "value").write_text("old")
    (kept / "dest").symlink_to(private)
    (kept / "leaf.py").symlink_to(private / "value")
    (kept / "overwrite.py").hardlink_to(private / "value")
    command = lead.keep_originals(iter(["dest/a.py", "leaf.py", "overwrite.py", "normal.py"]))
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(kept))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout.splitlines() == ["kept"]
    assert (kept / "normal.py").read_text() == "safe"
    assert not (private / "a.py").exists()
    assert (private / "value").read_text() == "old"
    assert (kept / "leaf.py").is_symlink()
    assert (kept / "overwrite.py").samefile(private / "value")
    assert not (kept / "overwrite.py").is_symlink()
    assert (kept / "dest").is_symlink()
