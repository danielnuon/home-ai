"""The installed Brain reads the Phase 8 pages from the operations daemon (decision 223).

Schedule, Services, System and Backups come from the scheduler and the watchdog, and every
degraded mode in force shows as a banner on every page.
"""

import dataclasses
import json
import os
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aiplatform.ipc import JsonLineServer
from aiplatform.operations import prune
from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.modes import BY_ID
from aiplatform.operations.runners import Paths, built_runners
from aiplatform.operations.schedule import load_schedule
from aiplatform.operations.scheduler import Scheduler
from aiplatform.operations.service import OpsService
from aiplatform.operations.store import OpsStore
from control_center.app import create_app
from tests.aiplatform.conftest import RecordingAudit
from tests.control_center.conftest import empty_vault_service, make_config
from tests.control_center.test_live_data import _get_paths

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}
CONFIG = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"
WATCHDOG = {
    "services": {
        "secrets-broker": {"state": "running", "pid": 10, "restarts_in_window": 0},
        "audit-logger": {"state": "stopped_crash_loop", "pid": None, "restarts_in_window": 5},
    },
    "operations": {
        "degraded": {"thermal_serious": {"since": "2026-12-04T20:00:00+00:00", "drill": True}},
        "memory": {"level": "warning", "swap_gb": 0.4},
        "thermal": {"state": "serious", "step": "serious", "serious_minutes_today": 7},
        "drives": [
            {"id": "internal", "name": "Internal SSD", "used_pct": 86.0, "free_gb": 70.0,
             "size_gb": 500.0}
        ],
        "heartbeat": {"last_success": None, "signal": "not_set_up"},
    },
}  # fmt: skip


@pytest.fixture
def ops_dir() -> Iterator[Path]:
    """A short folder for the daemon's socket and files."""
    path = Path(tempfile.mkdtemp(prefix="aip-", dir="/tmp"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


@contextmanager
def ops_brain(ops_dir: Path, engine: str = "mock") -> Iterator[TestClient]:
    """Brain with live data and the scheduler daemon on a real socket, as the Owner."""
    status = ops_dir / "watchdog-status.json"
    status.write_text(json.dumps(WATCHDOG))
    scheduler = Scheduler(
        load_schedule(CONFIG),
        OpsStore(":memory:"),
        built_runners(
            Paths(
                ops_dir / "a.jsonl",
                ops_dir,
                log_root=ops_dir / "logs",
                personal_db=ops_dir / "personal.db",
                brief_dir=ops_dir / "briefs",
                tasks_db=ops_dir / "tasks.db",
            )
        ),
        MaintenanceLock(ops_dir / "m.lock"),
        RecordingAudit(),
    )
    service = OpsService(
        scheduler=scheduler,
        rules=prune.default_rules(ops_dir, ops_dir / "logs"),
        watchdog_status=status,
        backup_status=ops_dir / "starter.json",
        callers=frozenset({os.getuid()}),
        brief_dir=ops_dir / "briefs",
        gate=lambda op: {"quiet_hours": "22:00–06:00"} if op == "settings" else {"all": False},
    )
    scheduler.conditions = service.conditions
    scheduler.start(datetime.now(UTC))
    JsonLineServer(ops_dir / "ops.sock", service.handle).start_in_thread()
    with empty_vault_service(ops_dir / "vault") as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            ops="socket",
            ops_socket=ops_dir / "ops.sock",
            engine=engine,
            vault_socket=vault_socket,
        )
        with TestClient(create_app(config), headers=OWNER) as client:
            client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
            yield client


@pytest.fixture
def live(ops_dir: Path) -> Iterator[TestClient]:
    """Brain with live data and the scheduler daemon on a real socket, as the Owner."""
    with ops_brain(ops_dir) as client:
        yield client


def test_phase_8_pages_are_built(live: TestClient) -> None:
    """On ops alone, Schedule, System and Backups do their jobs; unplanned extras stay held."""
    areas = {a["path"]: a for a in live.get(f"{API}/build").json()["areas"]}
    for path in ("/schedule", "/system", "/backups"):
        assert areas[path]["status"] == "built", path
    assert areas["/services"]["status"] == "partial"  # restarts come from the engine
    held = live.get(f"{API}/services/brain/logs").json()
    assert held["error"] == "not_built"
    assert "no phase of the plan builds it yet" in held["reason"]
    assert areas["/"]["status"] == "not_built"  # no engine: no real threads


def test_schedule_is_the_real_schedule(live: TestClient) -> None:
    """Jobs come from schedule.yaml; unbuilt ones say so; a heavy clash is refused."""
    schedule = live.get(f"{API}/schedule").json()
    jobs = {j["id"]: j for j in schedule["jobs"]}
    assert jobs["restore-drill"]["when"] == "First Sun 06:30"
    assert jobs["account-sync"]["last_run"]["label"] == "Not built yet"
    assert jobs["backup-check"]["last_run"]["label"] == "not run yet"
    assert schedule["lock"]["label"] == "Free"
    paused = live.put(f"{API}/schedule/pruning/paused", json={"paused": True}).json()
    assert next(j for j in paused["jobs"] if j["id"] == "pruning")["paused"]
    clash = live.put(f"{API}/schedule/pruning/time", json={"time": "04:30"})
    assert clash.status_code == 409
    assert "already starts at 04:30" in clash.json()["reason"]


def test_system_services_and_backups_show_what_was_measured(live: TestClient) -> None:
    """No fixture figures: the watchdog's readings, its services and the backup history."""
    system = live.get(f"{API}/system").json()
    assert system["pressure_level"] == "warning"
    assert system["thermal"]["serious_minutes"] == 7
    assert system["drives"][0]["next_action"] == "holds new work at 90%"
    assert system["zones"] == [] and system["lanes"] == []
    assert system["pool"]["label"] == "not measured yet"  # no engine here: nothing made up
    assert system["pool"]["options"] == []
    services = live.get(f"{API}/services").json()
    rows = {s["id"]: s for s in services["groups"][0]["services"]}
    assert rows["audit-logger"]["status"]["label"] == "Stopped: crash loop"
    backups = live.get(f"{API}/backups").json()
    assert backups["mode"]["label"] == "Same disk"
    assert backups["drills"] == [] and backups["restore_points"] == []
    assert live.post(f"{API}/backups/prune-plan").status_code == 200


def test_degraded_modes_show_as_banners(live: TestClient) -> None:
    """A mode in force, here a drilled one, is a banner on every page (7.16 rule 6)."""
    state = live.get(f"{API}/platform").json()
    assert state["degraded"] == [BY_ID["thermal_serious"].banner]


def test_drills_are_desk_only(live: TestClient) -> None:
    """The page's pressure drill can't fake a degraded mode on the installed Brain."""
    answer = live.post(f"{API}/system/pressure-drill")
    assert answer.status_code == 409
    assert "at the desk" in answer.json()["reason"]


def test_every_api_answers_with_the_daemon_connected(live: TestClient) -> None:
    """With ops connected, unbuilt pages and held reads answer not_built, the rest answer 200."""
    for path in _get_paths(live):
        answer = live.get(f"{API}{path}")
        if answer.status_code == 404:
            assert answer.json()["error"] == "not_built", path
        else:
            assert answer.status_code == 200, (path, answer.text)
    assert live.get(f"{API}/schedule").status_code == 200
    for path in ("/finance/owner", "/finance/owner/sources/net-worth"):
        for headers in ({}, {"X-Step-Up": "made-up"}):
            locked = live.get(f"{API}{path}", headers=headers)  # decision 252: passkey first
            assert locked.status_code == 403, path
            assert locked.json()["error"] == "step_up_required"


def test_personal_lists_the_filed_briefs_only(live: TestClient) -> None:
    """Personal opens partly built: the 06:15 job's briefs, no fixtures, records still held."""
    areas = {a["path"]: a for a in live.get(f"{API}/build").json()["areas"]}
    assert areas["/personal"]["status"] == "partial"
    assert live.get(f"{API}/personal").json()["briefs"] == []
    assert live.post(f"{API}/schedule/daily-brief/run").status_code == 200
    for _ in range(50):
        personal = live.get(f"{API}/personal").json()
        if personal["briefs"]:
            break
        time.sleep(0.1)
    (brief,) = personal["briefs"]
    assert brief["kind"] == "daily"
    assert brief["title"].startswith("Daily brief · ")
    assert brief["summary"] == "Nothing due"
    assert brief["items"] == []
    for key in ("cases", "obligations", "domains", "rules", "sync", "checklist"):
        assert personal[key] == [], key
    assert live.post(f"{API}/cases", json={}).json()["error"] == "not_built"


def test_weekly_review_lists_as_weekly(live: TestClient) -> None:
    """A run of the Sunday job files a weekly review that Personal titles as one."""
    assert live.post(f"{API}/schedule/weekly-review/run").status_code == 200
    for _ in range(50):
        briefs = live.get(f"{API}/personal").json()["briefs"]
        if briefs:
            break
        time.sleep(0.1)
    (review,) = briefs
    assert review["kind"] == "weekly"
    assert review["title"].startswith("Weekly review · ")
    assert review["title"].endswith(" 18:00")
