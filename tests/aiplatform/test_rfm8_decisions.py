"""Preserve the Owner decision when a known problem recurs (rfm8bt)."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.maintenance.findings import Findings, parse_record
from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

GOOD = {
    "rule": "ruff:F401",
    "category": "dead-code",
    "title": "Unused import",
    "location": "src/app/main.py:12",
    "severity": 2,
    "confidence": 5,
    "blast_radius": 1,
    "effort": 1,
}


def test_preserves_wont_fix_when_known_finding_recurs(tmp_path: Path) -> None:
    """The original won't-fix disposition survives a newer scan with the same item."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    reg = Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC))

    # Build the first finding record
    record1 = parse_record(json.dumps(GOOD), "home-ai")

    # Write the first (older) scan with that single finding
    from aiplatform.jobs.scan_export import ScanExport, write

    file = tmp_path / "home-ai.jsonl"
    scan_time_1 = "2026-12-29T12:00:00+00:00"
    write(file, ScanExport("home-ai", "a" * 40, scan_time_1, (), (record1,)))

    # Import the scan via MaintenanceOps
    _ = MaintenanceOps(reg, scan_file=file)

    # Capture the id of the imported finding
    findings = reg.register("home-ai")
    assert len(findings) == 1
    fid = findings[0].id

    # Mark it won't-fix
    reg.set_status(fid, "wont-fix", reason="vendored third-party code")

    # Build a second finding with a different rule
    record2 = parse_record(json.dumps(GOOD | {"rule": "ruff:E501"}), "home-ai")

    # Write a newer scan with both findings
    scan_time_2 = "2026-12-30T10:00:00+00:00"
    write(file, ScanExport("home-ai", "b" * 40, scan_time_2, (), (record1, record2)))

    # Import the newer scan
    ops2 = MaintenanceOps(reg, scan_file=file)
    result2 = ops2.ops()["maintenance.findings"]({})

    # Verify both items exist with no duplicates
    listed = result2["findings"]
    assert len(listed) == 2
    ids = [f["id"] for f in listed]
    assert len(set(ids)) == 2

    # The original keeps its id and won't-fix disposition
    original = next(f for f in listed if f["id"] == fid)
    assert original["status"] == "wont-fix"
    assert original["reason"] == "vendored third-party code"

    # The other item has a new id and is open
    other = next(f for f in listed if f["id"] != fid)
    assert other["status"] == "open"

    # Assert the correct newer scan commit in the public output
    assert result2["scan"]["commit"] == "b" * 40

    conn.close()
