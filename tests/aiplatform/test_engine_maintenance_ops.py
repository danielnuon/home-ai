"""The engine's findings operations for Brain's Maintenance page (14.5; decision 239)."""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from aiplatform.maintenance.findings import Findings, parse_record
from aiplatform.pipeline_engine.endpoints import Callers
from aiplatform.pipeline_engine.maintenance_ops import GONE
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin

UID = os.getuid()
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


@pytest.fixture
def engine(tmp_path: Path) -> StandInEngine:
    """The stand-in engine on a tasks.db file; Brain is this test's user ID."""
    callers = Callers(brain=frozenset({UID}), adapter=frozenset({UID + 1}))
    return build_standin(StandInOptions(db_path=str(tmp_path / "tasks.db"), callers=callers))


def register(engine: StandInEngine) -> Findings:
    """A second view of the engine's register, as a scanner would write it."""
    path = engine.store.conn.execute("PRAGMA database_list").fetchone()[2]
    return Findings(sqlite3.connect(path, isolation_level=None))


def call(e: StandInEngine, op: str, uid: int = UID, **fields: Any) -> dict[str, Any]:
    """One request to the endpoints."""
    return e.endpoints.handle(uid, {"op": op} | fields)


def test_an_empty_register_lists_nothing(engine: StandInEngine) -> None:
    """No scans yet: the list is empty, not an error."""
    assert call(engine, "maintenance.findings") == {"ok": True, "findings": [], "scan": None}


def test_findings_are_listed_by_priority_and_fixed_ones_leave(engine: StandInEngine) -> None:
    """Shown findings come back highest priority first; a fixed one is not shown."""
    findings = register(engine)
    low, _ = findings.record(parse_record(json.dumps(GOOD), "demo"))
    high, _ = findings.record(parse_record(json.dumps(GOOD | {"rule": "x", "severity": 5}), "demo"))
    gone, _ = findings.record(parse_record(json.dumps(GOOD | {"rule": "y"}), "demo"))
    findings.set_status(gone, "fix-in-review", link="RR-ABCDEF")
    findings.set_status(gone, "fixed")
    listed = call(engine, "maintenance.findings")["findings"]
    assert [f["id"] for f in listed] == [high, low]
    assert listed[0]["priority"] == 25.0
    assert listed[0]["evidence"] == []


def test_wont_fix_needs_a_reason_and_reopen_undoes_it(engine: StandInEngine) -> None:
    """Won't-fix keeps the reason; reopen returns it to open; each refuses a repeat."""
    fid, _ = register(engine).record(parse_record(json.dumps(GOOD), "demo"))
    refused = call(engine, "maintenance.wont_fix", finding=fid, reason="  ")
    assert refused["ok"] is False
    assert "Say why" in refused["reason"]
    closed = call(engine, "maintenance.wont_fix", finding=fid, reason="vendored code")
    assert closed["finding"]["status"] == "wont-fix"
    assert closed["finding"]["reason"] == "vendored code"
    assert "already" in call(engine, "maintenance.wont_fix", finding=fid, reason="x")["reason"]
    assert call(engine, "maintenance.reopen", finding=fid)["finding"]["status"] == "open"
    assert "already open" in call(engine, "maintenance.reopen", finding=fid)["reason"]


def test_unknown_findings_and_other_users_are_refused(engine: StandInEngine) -> None:
    """An unknown id gets the not-found refusal; the adapter's user cannot call at all."""
    assert call(engine, "maintenance.reopen", finding="F-000000")["reason"] == GONE
    assert call(engine, "maintenance.findings", uid=UID + 1)["error"] == "forbidden"
    assert (
        call(engine, "maintenance.wont_fix", uid=UID + 1, finding="x", reason="y")["error"]
        == "forbidden"
    )


def test_the_page_is_partial_on_the_engine_only() -> None:
    """Maintenance opens in part on the engine; pausing and fix batches stay not built."""
    from pathlib import Path

    from control_center.build import derive
    from control_center.wiring import build_mock_backends

    mock, _ = build_mock_backends(live=True)
    assert derive(mock).statuses["/maintenance"][0] == "not_built"
    engine, _ = build_mock_backends(None, "standin", live=True, engine_dir=Path("/nonexistent"))
    states = derive(engine)
    assert states.statuses["/maintenance"][0] == "partial"
    held = {(r.method, r.template) for r in states.held if r.template.startswith("/maintenance")}
    assert held == {("PUT", "/maintenance/running"), ("POST", "/maintenance/fixes/{fix_id}/revert")}


def test_brain_maps_the_register_and_refusals(engine: StandInEngine) -> None:
    """EngineMaintenance shows the register and turns refusals into not-found or conflict."""
    from control_center.backends.engine.maintenance import NO_SCANS, EngineMaintenance
    from control_center.backends.errors import ConflictError, NotFoundError

    brain = EngineMaintenance(object(), engine.endpoints)  # type: ignore[arg-type]
    assert brain.maintenance().summary == NO_SCANS
    fid, _ = register(engine).record(parse_record(json.dumps(GOOD | {"location": ""}), "demo"))
    page = brain.maintenance()
    assert page.summary == "1 open findings · 0 won't-fix"
    assert page.findings[0].meta == "dead-code · whole repository · priority 10.0"
    assert page.findings[0].severity == "low"
    closed = brain.wont_fix(fid, "vendored")
    assert (closed.state, closed.reason) == ("wont_fix", "vendored")
    with pytest.raises(ConflictError):
        brain.wont_fix(fid, "again")
    with pytest.raises(NotFoundError):
        brain.reopen_finding("F-000000")
    assert brain.reopen_finding(fid).state == "open"


def test_bad_file_before_good_returns_scan_not_none(tmp_path: Path) -> None:
    """A bad scan file before any good one shows scan with defaults, not None."""
    from aiplatform.maintenance.findings import Findings
    from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

    db_path = tmp_path / "tasks.db"
    conn = sqlite3.connect(str(db_path))
    findings = Findings(conn)

    scan_file = tmp_path / "scan.jsonl"
    # Create a symlink so os.open with O_NOFOLLOW fails with OSError
    os.symlink("/nonexistent", str(scan_file))

    ops = MaintenanceOps(findings, scan_file=scan_file)
    result = ops._list({})
    assert result["scan"] is not None
    assert result["scan"]["problem"] == "unreadable"
    assert result["scan"]["scanned"] == ""
    assert result["scan"]["commit"] == ""
    assert result["scan"]["incomplete"] == []


def test_failed_open_clears_stamp(tmp_path: Path) -> None:
    """After an OSError on open, the stamp is cleared so a good file can be re-imported."""
    from unittest.mock import patch

    from aiplatform.maintenance.findings import Findings
    from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps

    db_path = tmp_path / "tasks.db"
    conn = sqlite3.connect(str(db_path))
    findings = Findings(conn)

    scan_file = tmp_path / "scan.jsonl"
    commit = "a" * 40
    export_text = (
        '{"version":1,"repo":"home-ai","commit":"'
        + commit
        + '","scanned":"2025-01-01T00:00:00+00:00",'
        '"incomplete":[],"count":0}\n'
    )
    scan_file.write_text(export_text)

    ops = MaintenanceOps(findings, scan_file=scan_file)
    ops._import()
    assert ops._stamp is not None
    assert ops._header is not None
    assert ops._unreadable is False

    # Simulate an OSError on open (e.g., permission denied)
    with patch("os.open", side_effect=OSError("permission denied")):
        ops._import()
        assert ops._unreadable is True
        assert ops._stamp is None

    # The good file should now be re-imported since the stamp was cleared
    ops._import()
    assert ops._stamp is not None
    assert ops._header is not None
    assert ops._unreadable is False
