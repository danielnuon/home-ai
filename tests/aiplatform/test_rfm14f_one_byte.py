"""Tests for one-byte-at-a-time writes in scan export (rfm14f)."""

import os
import unittest.mock
from pathlib import Path

import pytest

from aiplatform.jobs.scan_export import ScanExport, to_text, write


def test_one_byte_at_a_time(tmp_path: Path) -> None:
    """Each os.write call writes exactly one byte; file must be correct."""
    export = ScanExport(
        repo="r",
        commit="a" * 40,
        scanned="2024-01-01T00:00:00+00:00",
        incomplete=(),
        records=(),
    )
    path = tmp_path / "export.txt"
    expected = to_text(export).encode()
    real_os_write = os.write
    n = 0

    def one_byte_write(fd: int, data: bytes) -> int:
        nonlocal n
        n += 1
        return real_os_write(fd, data[:1])

    with unittest.mock.patch("os.write", one_byte_write):
        write(path, export)
    assert n == len(expected)
    assert path.read_bytes() == expected
    assert list(tmp_path.iterdir()) == [path]


def test_close_failure_on_write(tmp_path: Path) -> None:
    """os.close raises after mkstemp: OSError propagates, old file intact, no orphan."""
    export = ScanExport(
        repo="r",
        commit="a" * 40,
        scanned="2024-01-01T00:00:00+00:00",
        incomplete=(),
        records=(),
    )
    path = tmp_path / "export.txt"
    old_bytes = b"old content"
    path.write_bytes(old_bytes)

    close_count = 0
    real_os_close = os.close

    def failing_close(fd: int) -> None:
        nonlocal close_count
        close_count += 1
        real_os_close(fd)
        if close_count == 1:
            raise OSError("close failed")

    with unittest.mock.patch("os.close", failing_close), pytest.raises(OSError):
        write(path, export)

    # Exactly one close attempt
    assert close_count == 1
    # Old destination bytes still intact
    assert path.read_bytes() == old_bytes
    # No orphan .tmp file
    contents = list(tmp_path.iterdir())
    assert len(contents) == 1
    assert contents[0].name == "export.txt"


def test_replace_failure_preserves_report(tmp_path: Path) -> None:
    """os.replace raises OSError: old file unchanged, no orphan, raises."""
    export = ScanExport(
        repo="r",
        commit="a" * 40,
        scanned="2024-01-01T00:00:00+00:00",
        incomplete=(),
        records=(),
    )
    path = tmp_path / "export.txt"
    old_bytes = b"old content"
    path.write_bytes(old_bytes)

    with (
        unittest.mock.patch("os.replace", side_effect=OSError("replace failed")),
        pytest.raises(OSError),
    ):
        write(path, export)

    # Old destination bytes still intact
    assert path.read_bytes() == old_bytes
    # No orphan .tmp file
    contents = list(tmp_path.iterdir())
    assert len(contents) == 1
    assert contents[0].name == "export.txt"
