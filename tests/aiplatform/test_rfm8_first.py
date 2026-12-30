"""Tests for MaintenanceOps scan import (rfm8-first)."""

import json
import sqlite3
import unittest.mock
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.maintenance.findings import Findings, parse_record
from tests.aiplatform.test_engine_maintenance_ops import GOOD


def _make_register() -> Findings:
    """A Findings over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC)), conn


def _rec(name: str) -> str:
    """A valid record JSON string: GOOD with a different rule name."""
    return json.dumps(GOOD | {"rule": name})


def test_scan_import_first_list_returns_findings_and_header(tmp_path: Path) -> None:
    """First list imports two findings and returns the scan header."""
    reg, conn = _make_register()
    file = tmp_path / "home-ai.jsonl"

    # Lazily import ScanExport inside the test
    from aiplatform.jobs.scan_export import ScanExport, write

    r1 = parse_record(_rec("ruff:F401"), "home-ai")
    r2 = parse_record(_rec("ruff:E501"), "home-ai")

    write(
        file,
        ScanExport(
            "home-ai",
            "a" * 40,
            "2026-12-29T12:00:00+00:00",
            (),
            (r1, r2),
        ),
    )

    # Patch import_scan to track calls
    with unittest.mock.patch.object(reg, "import_scan", wraps=reg.import_scan) as mock_import:
        from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

        ops = MaintenanceOps(reg, scan_file=file)
        result = ops.ops()["maintenance.findings"]({})

        # Assert first list returns scan header with problem "", scanned timestamp,
        # commit, incomplete=[] and two findings
        assert result["problem"] == ""
        assert result["scanned"] == "2026-12-29T12:00:00+00:00"
        assert result["commit"] == "a" * 40
        assert result["incomplete"] == []
        assert len(result["findings"]) == 2

        # Exactly one import_scan call across this first list
        assert mock_import.call_count == 1
        call_args = mock_import.call_args
        assert call_args[0][0] == "home-ai"
        assert len(call_args[0][1]) == 2
        assert call_args[1]["complete"] is True

        # Second list yields identical findings and identical scan metadata,
        # with a SINGLE import call across both lists
        result2 = ops.ops()["maintenance.findings"]({})

        assert result2["findings"] == result["findings"]
        assert result2["scanned"] == result["scanned"]
        assert result2["commit"] == result["commit"]
        assert result2["incomplete"] == result["incomplete"]
        assert result2["problem"] == ""

        # Still only one import call total
        assert mock_import.call_count == 1

    conn.close()


def test_scan_import_no_additional_changes_on_restart(tmp_path: Path) -> None:
    """Fresh MaintenanceOps over the same register and scan records nothing."""
    reg, conn = _make_register()
    file = tmp_path / "home-ai.jsonl"

    from aiplatform.jobs.scan_export import ScanExport, write

    r1 = parse_record(_rec("ruff:F401"), "home-ai")
    r2 = parse_record(_rec("ruff:E501"), "home-ai")

    write(
        file,
        ScanExport(
            "home-ai",
            "a" * 40,
            "2026-12-29T12:00:00+00:00",
            (),
            (r1, r2),
        ),
    )

    from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

    ops = MaintenanceOps(reg, scan_file=file)
    _ = ops.ops()["maintenance.findings"]({})

    total_before = conn.total_changes

    # Create fresh MaintenanceOps over the same existing register and scan
    ops2 = MaintenanceOps(reg, scan_file=file)
    result = ops2.ops()["maintenance.findings"]({})

    total_after = conn.total_changes

    # Verify no additional database changes
    assert total_after == total_before
    # Verify the findings are still there
    assert len(result["findings"]) == 2
    # Verify the scan metadata is the same
    assert result["scanned"] == "2026-12-29T12:00:00+00:00"
    assert result["commit"] == "a" * 40
    assert result["incomplete"] == []
    assert result["problem"] == ""

    conn.close()


def test_scan_import_none_file_returns_none_scan(tmp_path: Path) -> None:
    """No file: scan is None."""
    reg, conn = _make_register()

    from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

    ops = MaintenanceOps(reg, scan_file=None)
    result = ops.ops()["maintenance.findings"]({})

    assert result["scan"] is None

    conn.close()


def test_scan_import_no_file_returns_none_scan(tmp_path: Path) -> None:
    """Scan file that does not exist: scan is None."""
    reg, conn = _make_register()
    nonexistent = tmp_path / "does-not-exist.jsonl"

    from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

    ops = MaintenanceOps(reg, scan_file=nonexistent)
    result = ops.ops()["maintenance.findings"]({})

    assert result["scan"] is None

    conn.close()
