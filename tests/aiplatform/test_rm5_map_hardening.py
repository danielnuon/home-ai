"""Tests for the planner map's file reading: special files and unreadable text."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import repo_map


def test_a_pipe_named_like_source_is_left_out(tmp_path: Path) -> None:
    """A named pipe is never read, so the map neither waits on it nor lists it."""
    pkg = tmp_path / "src"
    pkg.mkdir()
    (pkg / "good.py").write_text("def clean():\n    pass\n")
    os.mkfifo(pkg / "pipe.py")
    held = os.open(pkg / "pipe.py", os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(held, b"def leak():\n    pass\n")
        result = repo_map.repo_map(tmp_path, ["src"])
    finally:
        os.close(held)
    assert result == "## src/good.py\ndef clean()\n"


def test_a_null_byte_reads_as_does_not_parse(tmp_path: Path) -> None:
    """Source with a null byte is shown as not parsing instead of stopping the map."""
    pkg = tmp_path / "src"
    pkg.mkdir()
    (pkg / "bad.py").write_bytes(b"def f():\n    pass\n\x00\n")
    (pkg / "good.py").write_text("def clean():\n    pass\n")
    result = repo_map.repo_map(tmp_path, ["src"])
    assert result == "## src/bad.py\n(does not parse)\n\n## src/good.py\ndef clean()\n"


def test_a_file_one_byte_over_is_left_out_even_if_it_grows_late(tmp_path: Path) -> None:
    """Only the bytes up to the limit plus one are read; a longer file is not shown."""
    pkg = tmp_path / "src"
    pkg.mkdir()
    body = "def big():\n    pass\n"
    (pkg / "big.py").write_text(body + "#" * (repo_map.MAX_SOURCE_BYTES - len(body) + 1))
    assert repo_map.repo_map(tmp_path, ["src"]) == ""


@pytest.mark.parametrize(
    "text", ["x = 1" + " + 1" * 200_000 + "\n", "x = " + "-" * 100_000 + "1\n"]
)
def test_a_too_deep_file_reads_as_does_not_parse(tmp_path: Path, text: str) -> None:
    """Deeply nested or huge source files should be shown as not parsing."""
    pkg = tmp_path / "src"
    pkg.mkdir()
    (pkg / "deep.py").write_text(text)
    (pkg / "good.py").write_text("def clean():\n    pass\n")
    result = repo_map.repo_map(tmp_path, ["src"])
    assert result == "## src/deep.py\n(does not parse)\n\n## src/good.py\ndef clean()\n"
