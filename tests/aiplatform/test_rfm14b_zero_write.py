"""Tests for zero-write rejection in scan export (rfm14b)."""

import os
import unittest.mock
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.scan_export import ScanExport, write


def _make_export(
    repo: str = "test-repo",
    commit: str = "a" * 40,
    scanned: str | None = None,
    incomplete: tuple[str, ...] = (),
    records: tuple = (),
) -> ScanExport:
    """Create a ScanExport with the given fields."""
    if scanned is None:
        scanned = datetime.now(UTC).isoformat()
    return ScanExport(
        repo=repo,
        commit=commit,
        scanned=scanned,
        incomplete=incomplete,
        records=records,
    )


class TestZeroWriteRaisesOSError:
    """os.write returning zero should raise OSError and leave old file intact."""

    def test_zero_write_once(self, tmp_path: Path) -> None:
        """A zero write should raise OSError, keep old bytes, and clean up."""
        export = _make_export(records=())
        path = tmp_path / "export.txt"
        old_bytes = b"old content"
        path.write_bytes(old_bytes)

        call_count = 0

        def zero_write(fd: int, data: bytes) -> int:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return 0
            raise AssertionError("os.write called more than once")

        with unittest.mock.patch("os.write", zero_write), pytest.raises(OSError):
            write(path, export)

        assert call_count == 1
        assert path.read_bytes() == old_bytes
        contents = list(tmp_path.iterdir())
        assert len(contents) == 1
        assert contents[0].name == "export.txt"

    def test_three_bytes_then_zero(self, tmp_path: Path) -> None:
        """Three bytes then zero write: raise OSError, keep old bytes."""
        export = _make_export(records=())
        path = tmp_path / "export.txt"
        old_bytes = b"old content"
        path.write_bytes(old_bytes)

        call_count = 0
        real_os_write = os.write

        def three_then_zero(fd: int, data: bytes) -> int:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return real_os_write(fd, data[:3])
            return 0

        with unittest.mock.patch("os.write", three_then_zero), pytest.raises(OSError):
            write(path, export)

        assert call_count == 2
        assert path.read_bytes() == old_bytes
        contents = list(tmp_path.iterdir())
        assert len(contents) == 1
        assert contents[0].name == "export.txt"
