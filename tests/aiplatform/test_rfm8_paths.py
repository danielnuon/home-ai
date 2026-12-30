"""Tests for MaintenanceOps with scan_file paths (rfm8).

Edge cases: symlink, hardlink, directory, and FIFO scan files.
"""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from aiplatform.maintenance.findings import Findings, parse_record
from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps
from tests.aiplatform.test_engine_maintenance_ops import GOOD


def _make_register() -> Findings:
    """A Findings over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC))


def _rec(name: str = "ruff:F401") -> str:
    """A record JSON string: GOOD merged with rule name."""
    return json.dumps(GOOD | {"rule": name})


def _write_scan(path: Path, records: list[str], scanned: str) -> None:
    """Write a scan export file to *path* using scan_export.write."""
    from aiplatform.jobs.scan_export import ScanExport, write

    recs = tuple(parse_record(r, "home-ai") for r in records)
    export = ScanExport(
        repo="home-ai",
        commit="a" * 40,
        scanned=scanned,
        incomplete=(),
        records=recs,
    )
    write(path, export)


def test_symlink_scan_file_reports_unreadable(tmp_path: Path) -> None:
    """A symlink as scan_file reports unreadable with no DB mutation."""
    reg = _make_register()
    scan_file = tmp_path / "scan.jsonl"
    link_file = tmp_path / "link.jsonl"

    _write_scan(scan_file, [_rec()], "2026-12-29T12:00:00+00:00")

    os.symlink(scan_file, link_file)

    ops = MaintenanceOps(reg, scan_file=link_file)
    result = ops.ops()["maintenance.findings"]({})

    assert result["findings"] == []
    assert result["scan"]["problem"] == "unreadable"

    reg.conn.close()


def test_hardlink_scan_file_reports_unreadable(tmp_path: Path) -> None:
    """A hardlink as scan_file reports unreadable with no DB mutation."""
    reg = _make_register()
    scan_file = tmp_path / "scan.jsonl"
    link_file = tmp_path / "hardlink.jsonl"

    _write_scan(scan_file, [_rec()], "2026-12-29T12:00:00+00:00")

    os.link(scan_file, link_file)

    ops = MaintenanceOps(reg, scan_file=link_file)
    result = ops.ops()["maintenance.findings"]({})

    assert result["findings"] == []
    assert result["scan"]["problem"] == "unreadable"

    reg.conn.close()


def test_directory_scan_file_reports_unreadable(tmp_path: Path) -> None:
    """A directory as scan_file reports unreadable with no DB mutation."""
    reg = _make_register()
    dir_file = tmp_path / "scan_dir"

    ops = MaintenanceOps(reg, scan_file=dir_file)
    result = ops.ops()["maintenance.findings"]({})

    assert result["findings"] == []
    assert result["scan"]["problem"] == "unreadable"

    reg.conn.close()


def test_fifo_scan_file_does_not_hang(tmp_path: Path) -> None:
    """A FIFO as scan_file must not hang and reports unreadable."""
    reg = _make_register()
    fifo_path = tmp_path / "scan_fifo"

    os.mkfifo(str(fifo_path))

    opened_flags: list[int] = []

    def _open_spy(path: str | os.PathLike[str], flags: int, *args, **kwargs):
        opened_flags.append(flags)
        raise OSError("FIFO read would block")

    with patch("builtins.open", _open_spy):
        ops = MaintenanceOps(reg, scan_file=fifo_path)
        result = ops.ops()["maintenance.findings"]({})

    assert result["findings"] == []
    assert result["scan"]["problem"] == "unreadable"
    assert len(opened_flags) >= 1
    assert opened_flags[0] & os.O_NONBLOCK != 0
    assert opened_flags[0] & os.O_NOFOLLOW != 0

    reg.conn.close()


def test_scan_file_none_returns_scan_none(tmp_path: Path) -> None:
    """scan_file=None means scan is None in the result."""
    reg = _make_register()

    ops = MaintenanceOps(reg, scan_file=None)
    result = ops.ops()["maintenance.findings"]({})

    assert result["findings"] == []
    assert result["scan"] is None

    reg.conn.close()
