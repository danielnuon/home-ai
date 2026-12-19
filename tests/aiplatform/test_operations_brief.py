"""Tests for the daily brief runner and briefs.recent operation (spec 20.13)."""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.runners import Paths, built_runners
from aiplatform.operations.schedule import load_schedule
from aiplatform.operations.scheduler import RunContext, Scheduler
from aiplatform.operations.service import BRAIN_OPS, OpsService
from aiplatform.operations.store import OpsStore
from aiplatform.personal.store import Records, migrate
from aiplatform.pipeline_engine.store import WorkStore
from tests.aiplatform.conftest import RecordingAudit

CONFIG = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"
JOB = next(j for j in load_schedule(CONFIG) if j.id == "daily-brief")


def paths(tmp_path: Path) -> Paths:
    """Job paths with personal.db and the briefs folder under ``tmp_path``."""
    return Paths(
        audit_log=tmp_path / "a.jsonl",
        data_root=tmp_path,
        personal_db=tmp_path / "personal.db",
        brief_dir=tmp_path / "briefs",
        tasks_db=tmp_path / "tasks.db",
    )


def run_at(tmp_path: Path, started: datetime) -> str:
    """Run the daily-brief job as the scheduler would, started at ``started``."""
    run = built_runners(paths(tmp_path))["daily-brief"]
    return run(RunContext(job=JOB, started=started, deadline=None))


def service(tmp_path: Path, callers: frozenset[int] | None = None) -> OpsService:
    """The scheduler's service, reading briefs from ``tmp_path / "briefs"``."""
    scheduler = Scheduler(
        load_schedule(CONFIG),
        OpsStore(":memory:"),
        {},
        MaintenanceLock(tmp_path / "m.lock"),
        RecordingAudit(),
    )
    return OpsService(
        scheduler=scheduler,
        rules=[],
        watchdog_status=tmp_path / "w.json",
        backup_status=tmp_path / "b.json",
        callers=callers if callers is not None else frozenset({os.getuid()}),
        brief_dir=tmp_path / "briefs",
    )


def add_due_case(db: Path) -> None:
    """Create ``db`` with principal Me and one case due 2026-12-05."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    records = Records(conn)
    records.insert(
        "principals", {"id": "me", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    records.insert(
        "cases",
        {
            "domain": "legal",
            "principal": "me",
            "status": "open",
            "title": "File the form",
            "due": "2026-12-05T00:00:00Z",
            "source": "owner",
            "created": "2026-11-01T00:00:00Z",
            "updated": "2026-11-01T00:00:00Z",
        },
        actor="t",
    )
    conn.commit()
    conn.close()


def test_daily_brief_is_built(tmp_path: Path) -> None:
    """``daily-brief`` is a key of ``built_runners``."""
    assert "daily-brief" in built_runners(paths(tmp_path))


def test_daily_brief_nothing_due(tmp_path: Path) -> None:
    """No cases: ``Nothing due``, and the JSON file exists."""
    started = datetime(2026, 12, 5, 14, 15, tzinfo=UTC)
    outcome = run_at(tmp_path, started)
    assert outcome == "brief for 2026-12-05: Nothing due"
    assert (tmp_path / "briefs" / "daily-2026-12-05.json").exists()


def test_daily_brief_late_utc_names_prev_day(tmp_path: Path) -> None:
    """07:00 UTC Dec 6 is 23:00 Dec 5 local, so the brief is Dec 5's."""
    outcome = run_at(tmp_path, datetime(2026, 12, 6, 7, 0, tzinfo=UTC))
    assert outcome == "brief for 2026-12-05: Nothing due"
    assert [p.name for p in (tmp_path / "briefs").glob("*.json")] == ["daily-2026-12-05.json"]


def test_daily_brief_midnight_local_names_same_day(tmp_path: Path) -> None:
    """08:00 UTC Dec 6 is 00:00 Dec 6 local, so the brief is Dec 6's."""
    outcome = run_at(tmp_path, datetime(2026, 12, 6, 8, 0, tzinfo=UTC))
    assert outcome == "brief for 2026-12-06: Nothing due"
    assert [p.name for p in (tmp_path / "briefs").glob("*.json")] == ["daily-2026-12-06.json"]


def test_daily_brief_no_db_no_create(tmp_path: Path) -> None:
    """With no ``personal.db`` the run does not create it."""
    run_at(tmp_path, datetime(2026, 12, 5, 14, 15, tzinfo=UTC))
    assert not (tmp_path / "personal.db").exists()


def test_daily_brief_with_due_case(tmp_path: Path) -> None:
    """One due case gives ``1 due`` and its item line."""
    add_due_case(tmp_path / "personal.db")
    outcome = run_at(tmp_path, datetime(2026, 12, 5, 14, 15, tzinfo=UTC))
    assert outcome == "brief for 2026-12-05: 1 due"
    data = json.loads((tmp_path / "briefs" / "daily-2026-12-05.json").read_text())
    assert data["items"] == ["Me · Due: File the form (2026-12-05)"]


def test_briefs_recent_in_brain_ops() -> None:
    """``briefs.recent`` is in ``BRAIN_OPS``."""
    assert "briefs.recent" in BRAIN_OPS


def test_briefs_recent_empty(tmp_path: Path) -> None:
    """With no briefs folder the answer is an empty list."""
    result = service(tmp_path).handle(os.getuid(), {"op": "briefs.recent"})
    assert result == {"ok": True, "result": []}


def test_briefs_recent_two_runs(tmp_path: Path) -> None:
    """Two runs give two results, newest first, each of kind ``daily``."""
    run_at(tmp_path, datetime(2026, 12, 5, 14, 15, tzinfo=UTC))
    run_at(tmp_path, datetime(2026, 12, 6, 14, 15, tzinfo=UTC))
    result = service(tmp_path).handle(os.getuid(), {"op": "briefs.recent"})
    assert result["ok"] is True
    items = result["result"]
    assert [i["date"] for i in items] == ["2026-12-06", "2026-12-05"]
    assert all(i["kind"] == "daily" for i in items)


def test_briefs_recent_refused_caller(tmp_path: Path) -> None:
    """A caller not in ``callers`` is refused."""
    result = service(tmp_path, frozenset({os.getuid() + 1})).handle(
        os.getuid(), {"op": "briefs.recent"}
    )
    assert result == {"ok": False, "error": "refused"}


def test_runner_reads_approvals_threads_and_away_mode(tmp_path: Path) -> None:
    """With the gate and tasks.db, the brief lists approvals and threads; away shortens it."""
    tasks = tmp_path / "tasks.db"
    store = WorkStore(sqlite3.connect(tasks, isolation_level=None))
    thread = store.open_thread("atlas", "Renew passport")
    store.conn.execute("UPDATE threads SET state = 'needs_owner' WHERE id = ?", (thread,))
    store.conn.close()
    away = {"away_mode": "off"}
    pending = [
        {
            "id": "ap_1",
            "requested_by": "Atlas",
            "action_json": '{"tool": "mail.send"}',
            "data_class": "internal",
            "requested_at": 1796882340.0,
        }
    ]
    answers = {"pending": lambda: pending, "settings": lambda: away}
    run = built_runners(
        Paths(
            audit_log=tmp_path / "a.jsonl",
            data_root=tmp_path,
            personal_db=tmp_path / "personal.db",
            brief_dir=tmp_path / "briefs",
            tasks_db=tasks,
        ),
        gate=lambda op: answers[op](),
    )["daily-brief"]
    started = datetime(2026, 12, 10, 14, 15, tzinfo=UTC)
    run(RunContext(job=JOB, started=started, deadline=None))
    brief = json.loads((tmp_path / "briefs" / "daily-2026-12-10.json").read_text())["brief"]
    assert [a["ref"] for a in brief["approvals"]] == ["ap_1"]
    assert [t["title"] for t in brief["threads"]] == ["Renew passport · needs you"]
    away["away_mode"] = "on"
    run(RunContext(job=JOB, started=started, deadline=None))
    brief = json.loads((tmp_path / "briefs" / "daily-2026-12-10.json").read_text())["brief"]
    assert brief["away"] is True
    assert brief["threads"] == []
    assert [a["ref"] for a in brief["approvals"]] == ["ap_1"]


def test_runner_says_when_the_gate_is_down(tmp_path: Path) -> None:
    """A gate that does not answer gives one line saying so, never a silent empty list."""

    def down(_op: str) -> object:
        raise RuntimeError("down")

    run = built_runners(paths(tmp_path), gate=down)["daily-brief"]
    run(RunContext(job=JOB, started=datetime(2026, 12, 10, 14, 15, tzinfo=UTC), deadline=None))
    brief = json.loads((tmp_path / "briefs" / "daily-2026-12-10.json").read_text())["brief"]
    assert [a["ref"] for a in brief["approvals"]] == ["gate"]
