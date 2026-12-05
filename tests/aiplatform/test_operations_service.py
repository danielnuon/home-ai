"""Pruning and retention (12.6, 13.7), the built job runners, and the scheduler's socket."""

import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from aiplatform.ipc import JsonLineServer, call
from aiplatform.operations import prune
from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.runners import JobFailedError, Paths, built_runners
from aiplatform.operations.schedule import load_schedule
from aiplatform.operations.scheduler import RunContext, Scheduler
from aiplatform.operations.service import OpsService
from aiplatform.operations.store import OpsStore
from tests.aiplatform.conftest import RecordingAudit

CONFIG = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"
NOW = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)


def _aged(path: Path, days: float, text: str = "x" * 100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    old = time.time() - days * 86400
    os.utime(path, (old, old))
    return path


def test_prune_plans_first_and_applies_only_what_still_holds(tmp_path: Path) -> None:
    """Old scratch goes, week-old logs compress, month-old logs go, links and new files stay."""
    data, logs = tmp_path / "data", tmp_path / "logs"
    scratch = _aged(data / "work" / ".scratch" / "t1" / "a.txt", 8)
    fresh = _aged(data / "work" / ".scratch" / "t2" / "b.txt", 1)
    week = _aged(logs / "brain.log", 8)
    month = _aged(logs / "gate.log.gz", 31)
    outside = _aged(tmp_path / "elsewhere.txt", 90)
    (data / "work" / ".scratch" / "link").symlink_to(outside)
    rules = prune.default_rules(data, logs)
    entries = prune.plan(rules)
    assert {(e.path.name, e.action) for e in entries} == {
        ("a.txt", "delete"),
        ("brain.log", "compress"),
        ("gate.log.gz", "delete"),
    }
    assert scratch.exists()  # planning removes nothing
    os.utime(scratch)  # touched after the plan: no longer old enough
    changed, _freed = prune.apply(entries, rules)
    assert changed == 2
    assert scratch.exists() and fresh.exists() and outside.exists()
    assert not week.exists() and (logs / "brain.log.gz").exists()
    assert not month.exists()


def test_backup_runner_checks_the_status_and_the_audit_chain(tmp_path: Path) -> None:
    """The backup job runs the starter script at background priority and fails honestly."""
    status = tmp_path / "status.json"
    commands: list[list[str]] = []

    def fake(argv: object, _timeout: float | None) -> int:
        commands.append(list(argv))  # type: ignore[call-overload]
        return 0

    paths = Paths(audit_log=tmp_path / "audit.jsonl", data_root=tmp_path, backup_status=status)
    run = built_runners(paths, fake)["backup-check"]
    context = RunContext(job=load_schedule(CONFIG)[1], started=NOW, deadline=None)
    with pytest.raises(JobFailedError, match="no status"):
        run(context)
    status.write_text(json.dumps({"result": "ok", "mode": "same-disk"}))
    assert run(context) == "backup ok (same-disk); audit chain verified"
    assert commands[0][:2] == ["/usr/sbin/taskpolicy", "-b"]
    (tmp_path / "audit.jsonl").write_text("not a chain\n")
    with pytest.raises(JobFailedError, match="audit chain broken"):
        run(context)


@pytest.fixture
def service(tmp_path: Path) -> OpsService:
    """The service over the real schedule template with its built runners on test paths."""
    status = tmp_path / "watchdog-status.json"
    status.write_text(json.dumps({"operations": {"degraded": {}, "prune_wanted": False}}))
    scheduler = Scheduler(
        load_schedule(CONFIG),
        OpsStore(":memory:"),
        built_runners(
            Paths(audit_log=tmp_path / "a.jsonl", data_root=tmp_path, log_root=tmp_path / "logs")
        ),
        MaintenanceLock(tmp_path / "m.lock"),
        RecordingAudit(),
    )
    settings = {"away_mode": "off", "quiet_hours": "22:00–06:00"}
    ops = OpsService(
        scheduler=scheduler,
        rules=prune.default_rules(tmp_path, tmp_path / "logs"),
        watchdog_status=status,
        backup_status=tmp_path / "backup.json",
        callers=frozenset({os.getuid()}),
        gate=lambda op: settings if op == "settings" else {"all": False},
        clock=lambda: NOW,
    )
    scheduler.conditions = ops.conditions
    scheduler.start(NOW)
    return ops


def test_the_socket_answers_brain_and_refuses_anyone_else(
    service: OpsService, sock_dir: Path
) -> None:
    """Brain's user reads the schedule and changes jobs; another user gets nothing."""
    path = sock_dir / "ops.sock"
    JsonLineServer(path, service.handle).start_in_thread()
    answer = call(path, {"op": "schedule.overview"})
    jobs = {j["id"]: j for j in answer["result"]["jobs"]}
    assert jobs["backup-check"]["built"] and not jobs["weekly-review"]["built"]
    assert answer["result"]["quiet_hours"] == "22:00–06:00"
    moved = call(path, {"op": "schedule.time", "job": "pruning", "at": "04:30"})
    assert moved["ok"] is False and "already starts at 04:30" in moved["message"]
    assert call(path, {"op": "schedule.pause", "job": "pruning", "paused": True})["ok"]
    assert service.scheduler.store.paused("pruning")
    assert call(path, {"op": "audit.export"})["error"] == "refused"
    outsider = OpsService(**{**vars(service), "callers": frozenset({os.getuid() + 1})})
    assert outsider.handle(os.getuid(), {"op": "schedule.overview"})["error"] == "refused"


def test_degraded_modes_and_the_kill_switch_hold_jobs(service: OpsService) -> None:
    """The watchdog's modes pause classes; a pulled kill switch holds the pipelines too."""
    service.watchdog_status.write_text(
        json.dumps({"operations": {"degraded": {"thermal_serious": {}}}})
    )
    assert service.conditions().paused_classes["background"] == "thermal_serious"
    service.gate = lambda op: {"all": True} if op == "kill_switch" else {"away_mode": "on"}
    conditions = service.conditions()
    assert conditions.away
    assert conditions.paused_classes["maintenance"] == "kill_switch"
    answer = service.handle(min(service.callers), {"op": "schedule.run", "job": "pruning"})
    assert answer["error"] == "conflict"


def test_a_drive_past_75_percent_runs_pruning_once_an_hour(service: OpsService) -> None:
    """prune_wanted from the watchdog starts the pruning job at once, not every tick."""
    service.watchdog_status.write_text(json.dumps({"operations": {"prune_wanted": True}}))
    service.tick()
    service.scheduler.wait_idle()
    service.clock = lambda: NOW + timedelta(minutes=1)
    service.tick()
    service.tick()
    runs = service.scheduler.store.runs("pruning")
    assert [r.outcome for r in runs] == ["ok"]


def test_backups_overview_shows_the_plan_without_pruning(
    service: OpsService, tmp_path: Path
) -> None:
    """A prune plan lists what would go; making and discarding it removes nothing."""
    old = _aged(tmp_path / "work" / ".scratch" / "x" / "old.txt", 10)
    caller = min(service.callers)
    plan = service.handle(caller, {"op": "prune.plan"})["result"]["plan"]
    assert [e["path"] for e in plan["entries"]] == [str(old)]
    assert old.exists()
    assert service.handle(caller, {"op": "prune.discard"})["result"]["plan"] is None
    assert service.handle(caller, {"op": "prune.discard"})["error"] == "conflict"
