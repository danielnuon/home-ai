"""Tests for MaintenanceOps scan import (rfm8-import-scan)."""

import json
import sqlite3
import unittest.mock
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from aiplatform.jobs.scan_export import ScanExport, write
from aiplatform.maintenance.findings import Findings, parse_record
from aiplatform.pipeline_engine.maintenance_ops import SCAN_REPO, MaintenanceOps

FIXED_TIME = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)

GOOD_RECORD = {
    "rule": "ruff:F401",
    "category": "dead-code",
    "title": "Unused import",
    "location": "src/app/main.py:12",
    "severity": 2,
    "confidence": 5,
    "blast_radius": 1,
    "effort": 1,
}

NEW_RECORD = {
    "rule": "ruff:E501",
    "category": "readability",
    "title": "Line too long",
    "location": "src/app/main.py:30",
    "severity": 1,
    "confidence": 5,
    "blast_radius": 1,
    "effort": 1,
}


def _make_scan_export(
    records: list[dict[str, Any]],
    scanned: datetime | None = None,
    incomplete: list[str] | None = None,
    commit: str = "a" * 40,
) -> ScanExport:
    """Build a ScanExport for writing to a file."""
    if scanned is None:
        scanned = FIXED_TIME - timedelta(hours=1)
    if incomplete is None:
        incomplete = []
    recs = [parse_record(json.dumps(r), SCAN_REPO) for r in records]
    return ScanExport(
        repo=SCAN_REPO,
        commit=commit,
        scanned=scanned.isoformat(),
        incomplete=tuple(incomplete),
        records=tuple(recs),
    )


def _make_findings(clock: Any) -> Findings:
    """Create an in-memory Findings register."""
    reg = Findings(sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None))
    reg._clock = clock
    return reg


def _write_scan(tmp_path: Path, export: ScanExport) -> Path:
    """Write a scan export to a file."""
    path = tmp_path / "home-ai.jsonl"
    write(path, export)
    return path


@pytest.fixture
def clock() -> Any:
    """Return a clock that always returns FIXED_TIME."""
    return unittest.mock.Mock(return_value=FIXED_TIME)


@pytest.fixture
def ops(findings: Findings, tmp_path: Path, clock: Any) -> MaintenanceOps:
    """A MaintenanceOps backed by the findings register."""
    export = _make_scan_export(
        [GOOD_RECORD, NEW_RECORD],
        scanned=FIXED_TIME - timedelta(hours=1),
    )
    scan_file = _write_scan(tmp_path, export)
    ops = MaintenanceOps(findings, scan_file=scan_file)
    return ops


@pytest.fixture
def findings(clock: Any) -> Findings:
    """An in-memory Findings register with a fixed clock."""
    return _make_findings(clock)


def test_first_list_imports_two_findings(ops: MaintenanceOps) -> None:
    """The first list call imports two findings and returns the header under scan."""
    result = ops._list({})
    assert len(result["findings"]) == 2
    assert result["scan"] is not None
    assert result["scan"]["scanned"] == (FIXED_TIME - timedelta(hours=1)).isoformat()
    assert result["scan"]["commit"] == "a" * 40
    assert result["scan"]["incomplete"] == []
    assert result["scan"]["problem"] == ""


def test_second_list_does_not_import_again(ops: MaintenanceOps) -> None:
    """A second list on the same object calls import_scan no second time."""
    # First call
    ops._list({})

    # Second call with wrapped import_scan
    with unittest.mock.patch.object(
        ops.findings, "import_scan", wraps=ops.findings.import_scan
    ) as mock_import:
        ops._list({})
        mock_import.assert_not_called()


def test_wont_fix_then_scan_keeps_id_and_status(tmp_path: Path, clock: Any) -> None:
    """After a finding is set to won't-fix, a later scan keeps its id, status and reason."""
    findings = _make_findings(clock)

    # Initial scan with two findings
    export = _make_scan_export(
        [GOOD_RECORD, NEW_RECORD],
        scanned=FIXED_TIME - timedelta(hours=2),
    )
    scan_file = _write_scan(tmp_path, export)
    ops = MaintenanceOps(findings, scan_file=scan_file)

    result = ops._list({})
    assert len(result["findings"]) == 2

    # Mark one finding as wont-fix
    finding = result["findings"][0]
    ops.findings.set_status(finding["id"], "wont-fix", reason="won't fix")

    # New scan with the same finding (same fingerprint) and one new finding
    new_finding = {
        "rule": "ruff:E741",
        "category": "bug",
        "title": "Ambiguous variable name",
        "location": "src/app/main.py:5",
        "severity": 1,
        "confidence": 5,
        "blast_radius": 1,
        "effort": 1,
    }
    export2 = _make_scan_export(
        [GOOD_RECORD, new_finding],
        scanned=FIXED_TIME - timedelta(hours=1),
    )
    scan_file2 = _write_scan(tmp_path, export2)
    ops._scan_file = scan_file2
    ops._stamp = None  # Force re-read

    result = ops._list({})
    assert len(result["findings"]) == 2

    # The wont-fix finding should keep its id, status and reason
    wont_fix_finding = next(f for f in result["findings"] if f["title"] == "Unused import")
    assert wont_fix_finding["status"] == "wont-fix"
    assert wont_fix_finding["reason"] == "won't fix"
    assert wont_fix_finding["id"] == finding["id"]

    # The new finding should be open
    new_finding = next(f for f in result["findings"] if f["title"] == "Ambiguous variable name")
    assert new_finding["status"] == "open"


def test_new_maintenance_ops_over_same_register_no_change(tmp_path: Path, clock: Any) -> None:
    """A new MaintenanceOps over the same register and file adds no database change."""
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    findings = Findings(conn)
    findings._clock = clock

    export = _make_scan_export(
        [GOOD_RECORD],
        scanned=FIXED_TIME - timedelta(hours=1),
    )
    scan_file = _write_scan(tmp_path, export)

    # First ops imports
    ops1 = MaintenanceOps(findings, scan_file=scan_file)
    ops1._list({})
    changes_after_first = conn.total_changes

    # Second ops over the same register and file
    ops2 = MaintenanceOps(findings, scan_file=scan_file)
    ops2._list({})
    changes_after_second = conn.total_changes

    assert changes_after_first == changes_after_second


def test_scan_file_none_gives_scan_none(clock: Any) -> None:
    """scan_file=None gives scan None."""
    findings = _make_findings(clock)
    ops = MaintenanceOps(findings)
    result = ops._list({})
    assert result["scan"] is None


def test_scan_file_nonexistent_gives_scan_none(tmp_path: Path, clock: Any) -> None:
    """A path that does not exist gives scan None."""
    findings = _make_findings(clock)
    nonexistent = tmp_path / "does_not_exist.jsonl"
    ops = MaintenanceOps(findings, scan_file=nonexistent)
    result = ops._list({})
    assert result["scan"] is None
