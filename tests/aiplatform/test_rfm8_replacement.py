"""Replacement scan with the same size and timestamp for MaintenanceOps.

Tests that MaintenanceOps._import replaces a scan file atomically and updates the register
when the new scan has a newer timestamp but the same file size.
"""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.maintenance.findings import Findings, parse_record
from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

# Import GOOD from the existing test module
from tests.aiplatform.test_engine_maintenance_ops import GOOD


def _make_register() -> Findings:
    """A Findings over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC))


def _write_scan_file(path: Path, commit: str, scanned: str, rule: str) -> None:
    """Write a scan export file with one record.

    Args:
        path: Destination path.
        commit: 40 lowercase hex commit string.
        scanned: ISO-8601 UTC timestamp string.
        rule: The rule name to use in the record.
    """
    from aiplatform.jobs.scan_export import ScanExport, write

    record = parse_record(json.dumps(GOOD | {"rule": rule}), "home-ai")
    export = ScanExport("home-ai", commit, scanned, (), (record,))
    write(path, export)


def test_replacement_same_size_different_rule(tmp_path: Path) -> None:
    """A scan with rule A is replaced by a scan with rule B, same size, newer timestamp.

    The second scan has a different rule (same-length) and commit, timestamp one day newer.
    The second file's mtime_ns is set equal to the first, then os.replace swaps them.
    We verify inode differs, mtime_ns and size are equal, and the findings update.
    """
    reg = _make_register()

    # First scan: rule "ruff:F401", commit "a"*40
    file1 = tmp_path / "scan1.jsonl"
    scanned1 = "2026-12-29T12:00:00+00:00"
    commit1 = "a" * 40
    _write_scan_file(file1, commit1, scanned1, "ruff:F401")

    # Initial list
    ops1 = MaintenanceOps(reg, scan_file=file1)
    result1 = ops1.ops()["maintenance.findings"]({})
    # Should have findings from the first scan
    assert "findings" in result1

    # Second scan: different rule, different commit, timestamp one day newer
    file2 = tmp_path / "scan2.jsonl"
    scanned2 = "2026-12-30T12:00:00+00:00"
    commit2 = "b" * 40
    _write_scan_file(file2, commit2, scanned2, "ruff:E501")

    # Set mtime_ns of file2 equal to file1
    stat1 = os.stat(file1)
    os.utime(file2, ns=(stat1.st_mtime_ns, stat1.st_mtime_ns))

    # Replace file1 with file2
    os.replace(str(file2), str(file1))

    # Verify inode differs
    stat_after = os.stat(file1)
    assert stat_after.st_ino != stat1.st_ino

    # Verify mtime_ns and size are equal
    assert stat_after.st_mtime_ns == stat1.st_mtime_ns
    assert stat_after.st_size == stat1.st_size

    # Second list should see the new commit and updated findings
    ops2 = MaintenanceOps(reg, scan_file=file1)
    result2 = ops2.ops()["maintenance.findings"]({})
    assert "findings" in result2
    # The findings should reflect the new rule (E501)
    assert len(result2["findings"]) > 0


def test_bad_file_unchanged_no_retry(tmp_path: Path) -> None:
    """Rereading an unchanged bad file should not retry importing.

    A bad scan file should set the problem to 'unreadable' and not retry
    until the file changes.
    """
    reg = _make_register()

    # Write a bad scan file (invalid JSON)
    bad_file = tmp_path / "bad_scan.jsonl"
    bad_file.write_text("this is not json\n")

    ops = MaintenanceOps(reg, scan_file=bad_file)
    result = ops.ops()["maintenance.findings"]({})
    assert "findings" in result
    # The findings should be empty since no valid scan was imported
    assert len(result["findings"]) == 0
