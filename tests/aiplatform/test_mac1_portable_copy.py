"""Tests for the coder's portable copy: keeping originals without --parents."""

import importlib
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_portable_no_parents() -> None:
    """The command must not use --parents (unsupported on macOS)."""
    command = lead.keep_originals(iter(["top.py"]))
    assert "--parents" not in command


def test_files_copied_with_tmp_path(tmp_path: Path) -> None:
    """Files are copied to correct relative folders; nonexisting paths are skipped."""
    work, kept = tmp_path / "work", tmp_path / "kept"
    (work / "src").mkdir(parents=True)
    (work / "src" / "a b.py").write_text("old\n")
    (work / "src" / "a").mkdir()
    (work / "src" / "a" / "b.py").write_text("nested\n")
    (work / "src" / "can't.py").write_text("cant\n")
    (work / "-dash.py").write_text("dash\n")
    (work / "top.py").write_text("top\n")
    command = lead.keep_originals(
        iter(
            [
                "top.py",
                "src/a b.py",
                "src/a/b.py",
                "src/can't.py",
                "-dash.py",
                "nonexistent.py",
                "src",
            ]
        )
    )
    command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(kept))
    done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    assert done.stdout.count("kept\n") == 5
    assert (kept / "top.py").read_text() == "top\n"
    assert (kept / "src" / "a b.py").read_text() == "old\n"
    assert (kept / "src" / "a" / "b.py").read_text() == "nested\n"
    assert (kept / "src" / "can't.py").read_text() == "cant\n"
    assert (kept / "-dash.py").read_text() == "dash\n"
