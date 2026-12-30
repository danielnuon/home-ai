"""Preserve the last good scan after a bad replacement (rfm8-corrupt)."""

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


def _write_scan_file(path: Path, export) -> None:
    """Write a scan export to *path* (imported inside the test only)."""
    from aiplatform.jobs.scan_export import write

    write(path, export)


def _make_export(
    rule: str, scanned: str = "2026-12-29T12:00:00+00:00", incomplete: tuple = ()
) -> object:
    """A ScanExport for the given rule name."""
    from aiplatform.jobs.scan_export import ScanExport

    record = parse_record(json.dumps(GOOD | {"rule": rule}), "home-ai")
    return ScanExport("home-ai", "a" * 40, scanned, incomplete, (record,))


def _import_ops(path: Path) -> dict:
    """Import MaintenanceOps locally and call the list operation."""
    reg = _make_register()
    ops = MaintenanceOps(reg, scan_file=path)
    return ops.ops()["maintenance.findings"]({})


def test_first_good_scan_returns_scan_header() -> None:
    """A first good scan returns the scan header with empty problem."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_good.jsonl")
    _write_scan_file(path, export)
    try:
        result = _import_ops(path)
        assert "scan" in result
        assert result["scan"]["problem"] == ""
        assert result["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"
    finally:
        path.unlink(missing_ok=True)


def test_truncated_json_preserves_last_good() -> None:
    """A file with truncated JSON does not erase the last good scan."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_trunc.jsonl")
    _write_scan_file(path, export)

    # First good import
    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with truncated JSON (cut in the middle)
    text = "{'rule': 'ruff:F401', 'cat"
    path.write_text(text, encoding="utf-8")

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"
    assert result2["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"


def test_malformed_utf8_preserves_last_good() -> None:
    """A file with malformed UTF-8 does not erase the last good scan."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_utf8.jsonl")
    _write_scan_file(path, export)

    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with malformed UTF-8
    path.write_bytes(b"header\n\x80\x81\x82")

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"
    assert result2["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"


def test_wrong_repository_preserves_last_good() -> None:
    """A scan with a wrong repository does not erase the last good scan."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_repo.jsonl")
    _write_scan_file(path, export)

    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with wrong repo in header
    from aiplatform.jobs.scan_export import ScanExport

    record = parse_record(json.dumps(GOOD | {"rule": "ruff:E501"}), "other-repo")
    bad_export = ScanExport("other-repo", "b" * 40, "2026-12-30T12:00:00+00:00", (), (record,))
    _write_scan_file(path, bad_export)

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"
    assert result2["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"


def test_duplicate_header_field_preserves_last_good() -> None:
    """A header with duplicate fields does not erase the last good scan."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_dup.jsonl")
    _write_scan_file(path, export)

    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with duplicate header field
    path.write_text(
        '{"version": 1, "repo": "home-ai", "commit": "a"*40, "scanned": "2026-12-30T12:00:00+00:00", "incomplete": [], "count": 0, "count": 1}',
        encoding="utf-8",
    )

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"
    assert result2["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"


def test_incomplete_final_record_preserves_last_good() -> None:
    """A file with an incomplete final record does not erase the last good scan."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_incomplete.jsonl")
    _write_scan_file(path, export)

    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with a valid header but truncated record line
    from aiplatform.jobs.scan_export import ScanExport

    record = parse_record(json.dumps(GOOD | {"rule": "ruff:E501"}), "home-ai")
    good_export = ScanExport("home-ai", "c" * 40, "2026-12-30T12:00:00+00:00", (), (record,))
    from aiplatform.jobs.scan_export import to_text

    full_text = to_text(good_export)
    # Truncate the record line in the middle
    truncated = full_text[: len(full_text) // 2]
    path.write_text(truncated, encoding="utf-8")

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"
    assert result2["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"


def test_file_exceeding_max_bytes_preserves_last_good() -> None:
    """A file one byte beyond MAX_BYTES does not erase the last good scan."""
    export = _make_export("ruff:F401")
    path = Path("/tmp/_rfm8_max.jsonl")
    _write_scan_file(path, export)

    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with a file that exceeds MAX_BYTES by one byte
    from aiplatform.jobs.scan_export import MAX_BYTES

    big_text = "x" * (MAX_BYTES + 1)
    path.write_bytes(big_text.encode("utf-8"))

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"
    assert result2["scan"]["scanned"] == "2026-12-29T12:00:00+00:00"


def test_newer_good_replacement_clears_problem() -> None:
    """A subsequent newer good replacement clears the unreadable problem."""
    export1 = _make_export("ruff:F401", scanned="2026-12-29T12:00:00+00:00")
    path = Path("/tmp/_rfm8_recover.jsonl")
    _write_scan_file(path, export1)

    result1 = _import_ops(path)
    assert result1["scan"]["problem"] == ""

    # Replace with a corrupt file
    path.write_text("corrupt data", encoding="utf-8")

    result2 = _import_ops(path)
    assert result2["scan"]["problem"] == "unreadable"

    # Replace with a newer good scan
    export2 = _make_export("ruff:E501", scanned="2026-12-31T12:00:00+00:00")
    _write_scan_file(path, export2)

    result3 = _import_ops(path)
    assert result3["scan"]["problem"] == ""
    assert result3["scan"]["scanned"] == "2026-12-31T12:00:00+00:00"
