"""Retain missing findings until a complete scan (rfm8)."""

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


def _make_register() -> Findings:
    """A Findings over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC))


def _rec(name: str) -> str:
    """A JSON record string from GOOD with a rule name."""
    return json.dumps(GOOD | {"rule": name})


def _write_scan(
    tmp_path: Path, scanned: str, incomplete: tuple[str, ...], records: tuple[str, ...]
) -> Path:
    """Write a scan export file and return its path.

    Imports ScanExport only inside this helper so collection works
    even when aiplatform.jobs.scan_export does not yet exist.
    """
    from aiplatform.jobs.scan_export import ScanExport, write

    file = tmp_path / f"scan_{scanned.replace(':', '')}.jsonl"
    recs = tuple(parse_record(rec, "home-ai") for rec in records)
    export = ScanExport("home-ai", "a" * 40, scanned, incomplete, recs)
    write(file, export)
    return file


def test_two_findings_then_partial_then_complete(tmp_path: Path) -> None:
    """Two findings, a partial scan keeps both, a complete scan drops the unseen one."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    reg = Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC))

    r1 = _rec("ruff:F401")
    r2 = _rec("ruff:E501")

    file = _write_scan(tmp_path, "2026-12-29T12:00:00+00:00", (), (r1, r2))
    ops = MaintenanceOps(reg, scan_file=file)
    result = ops.ops()["maintenance.findings"]({})

    assert len(result["findings"]) == 2
    ids_before = {f["id"] for f in result["findings"]}
    locs_before = {f["location"] for f in result["findings"]}
    assert locs_before == {"src/app/main.py:12"}

    # Replace with a newer partial scan containing just r1, incomplete
    file = _write_scan(
        tmp_path,
        "2026-12-29T13:00:00+00:00",
        ("pytest",),
        (r1,),
    )
    ops = MaintenanceOps(reg, scan_file=file)
    result = ops.ops()["maintenance.findings"]({})

    # Both items still shown because the scan is incomplete
    assert len(result["findings"]) == 2
    ids_after_partial = {f["id"] for f in result["findings"]}
    assert ids_after_partial == ids_before

    # Replace with a newer complete scan of just r1
    file = _write_scan(
        tmp_path,
        "2026-12-29T14:00:00+00:00",
        (),
        (r1,),
    )
    ops = MaintenanceOps(reg, scan_file=file)
    result = ops.ops()["maintenance.findings"]({})

    # Only r1 remains; r2 was fixed by the complete scan
    assert len(result["findings"]) == 1
    remaining_id = result["findings"][0]["id"]
    assert remaining_id in ids_before

    # A reread does not change the results
    ops = MaintenanceOps(reg, scan_file=file)
    result2 = ops.ops()["maintenance.findings"]({})
    assert result2["findings"][0]["id"] == remaining_id

    conn.close()
