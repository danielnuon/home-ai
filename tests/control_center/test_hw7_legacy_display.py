"""Tests for legacy missing and malformed memory readings (hw7qt-watchdog-history).

Verifies absent memory, unknown/null levels, and malformed swap_gb values
are handled correctly by the /system endpoint.
"""

import copy
import dataclasses
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.control_center.test_ops_live import (
    API,
    CONFIG,
    OWNER,
    WATCHDOG,
    JsonLineServer,
    MaintenanceLock,
    OpsService,
    OpsStore,
    Paths,
    RecordingAudit,
    Scheduler,
    built_runners,
    create_app,
    empty_vault_service,
    load_schedule,
    make_config,
    prune,
)


@contextmanager
def _ops_client(ops_dir: Path, watchdog_data: dict) -> Iterator[TestClient]:
    """Build a client like ops_brain but with custom watchdog data."""
    status = ops_dir / "watchdog-status.json"
    status.write_text(json.dumps(watchdog_data))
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
            engine="mock",
            vault_socket=vault_socket,
        )
        with TestClient(create_app(config), headers=OWNER) as client:
            client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
            yield client


def test_absent_memory_exposes_not_measured() -> None:
    """Absent memory shows pressure 'not measured yet', status 'neutral', level 'normal'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"].pop("memory", None)
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["pressure"]["label"] == "not measured yet"
            assert system["pressure"]["status"] == "neutral"
            assert system["pressure_level"] == "normal"


def test_level_unknown_exposes_not_measured() -> None:
    """level 'unknown' shows pressure 'not measured yet', status 'neutral', level 'normal'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "unknown"}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["pressure"]["label"] == "not measured yet"
            assert system["pressure"]["status"] == "neutral"
            assert system["pressure_level"] == "normal"


def test_level_null_exposes_not_measured() -> None:
    """level null shows pressure 'not measured yet', status 'neutral', level 'normal'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": None}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["pressure"]["label"] == "not measured yet"
            assert system["pressure"]["status"] == "neutral"
            assert system["pressure_level"] == "normal"


def test_missing_swap_exposes_not_measured() -> None:
    """Missing swap_gb shows swap 'not measured yet'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "normal"}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["swap"] == "not measured yet"


def test_swap_true_exposes_not_measured() -> None:
    """swap_gb = True shows swap 'not measured yet'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "normal", "swap_gb": True}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["swap"] == "not measured yet"


def test_swap_negative_exposes_not_measured() -> None:
    """swap_gb = -1 shows swap 'not measured yet'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "normal", "swap_gb": -1}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["swap"] == "not measured yet"


def test_swap_string_exposes_not_measured() -> None:
    """swap_gb = '123 private' shows swap 'not measured yet'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "normal", "swap_gb": "123 private"}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["swap"] == "not measured yet"


def test_swap_zero_shows_gb_alert() -> None:
    """swap_gb = 0 shows '0 GB · alert at 2 GB'."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "normal", "swap_gb": 0}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["swap"] == "0 GB · alert at 2 GB"


def test_swap_0_4_shows_warning() -> None:
    """swap_gb = 0.4 shows '0.4 GB · alert at 2 GB' (original warning case)."""
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        ops_dir = Path(td)
        wd = copy.deepcopy(WATCHDOG)
        wd["operations"]["memory"] = {"level": "warning", "swap_gb": 0.4}
        with _ops_client(ops_dir, wd) as client:
            system = client.get(f"{API}/system").json()
            assert system["swap"] == "0.4 GB · alert at 2 GB"
            assert system["pressure_level"] == "warning"
