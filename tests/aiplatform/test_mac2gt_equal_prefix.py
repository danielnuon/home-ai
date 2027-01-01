"""Prove names starting with equals remain literal during sandbox copying."""

import importlib
import shutil
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_equal_prefix_literal(tmp_path: Path) -> None:
    """Files with leading equals stay literal; sh always runs; zsh -f too."""
    shells: list[list[str]] = [["sh"]]
    if shutil.which("zsh"):
        shells.append(["zsh", "-f"])
    for index, shell in enumerate(shells):
        root = tmp_path / str(index)
        work, kept = root / "work", root / "kept"
        work.mkdir(parents=True)
        kept.mkdir(parents=True)
        (work / "=sh").write_bytes(b"sh content\n")
        (work / "==").write_bytes(b"double equals\n")
        (work / "=not_an_executable").write_bytes(b"not executable\n")
        (work / "folder").mkdir()
        (work / "folder" / "=abc").write_bytes(b"folder equals\n")
        command = lead.keep_originals(iter(["=sh", "==", "=not_an_executable", "folder/=abc"]))
        command = command.replace("/work", str(work)).replace(lead.ORIGINALS, str(kept))
        done = subprocess.run(
            [*shell, "-c", command],
            capture_output=True,
            text=True,
            check=True,
        )
        assert done.stdout.count("kept\n") == 4
        assert (kept / "=sh").read_bytes() == b"sh content\n"
        assert (kept / "==").read_bytes() == b"double equals\n"
        assert (kept / "=not_an_executable").read_bytes() == b"not executable\n"
        assert (kept / "folder" / "=abc").read_bytes() == b"folder equals\n"
