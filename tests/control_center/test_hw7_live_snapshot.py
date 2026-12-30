"""Verify the actual System API through a temporary watchdog report."""

import copy
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.control_center.test_ops_live import (  # noqa: F401, F811
    API,
    WATCHDOG,
    ops_brain,
    ops_dir,
)


@contextmanager
def ops_brain_with_hardware(ops_dir: Path, hardware: dict) -> Iterator[TestClient]:  # noqa: F811
    """Brain with hardware injected into the watchdog-status.json file."""
    status = ops_dir / "watchdog-status.json"
    payload = copy.deepcopy(WATCHDOG)
    payload["operations"] = copy.deepcopy(WATCHDOG["operations"])
    payload["operations"]["hardware"] = hardware
    with ops_brain(ops_dir) as client:
        status.write_text(json.dumps(payload))
        yield client


def test_system_hardware_contains_real_values(ops_dir: Path) -> None:  # noqa: F811
    """Hardware from the watchdog JSON shows numeric values, pressure and thermal."""
    now = datetime.now(UTC)
    hardware = {
        "sampled_at": now.isoformat(),
        "cpu_percent": 12.5,
        "gpu_percent": 0,
        "core_count": 18,
        "memory_used_bytes": 1024,
        "memory_total_bytes": 8192,
        "swap_used_bytes": 1024,
        "disk_total_bytes": 3000,
        "disk_free_bytes": 800,
        "simulated": True,
        "secret_marker": "private-serial-223",
        "ticks": [1, 2, 3, 4],
    }
    with ops_brain_with_hardware(ops_dir, hardware) as client:
        resp = client.get(f"{API}/system")
        assert resp.status_code == 200
        system = resp.json()
        hw = system["hardware"]
        assert hw is not None
        assert hw["cpu_percent"] == 12.5
        assert hw["gpu_percent"] == 0
        assert hw["core_count"] == 18
        assert hw["memory_used_bytes"] == 1024
        assert hw["memory_total_bytes"] == 8192
        assert hw["swap_used_bytes"] == 1024
        assert hw["disk_total_bytes"] == 3000
        assert hw["disk_free_bytes"] == 800
        assert hw["simulated"] is False
        assert hw["pressure"] == "warning"
        assert hw["thermal"] == "serious"
        assert "secret_marker" not in hw
        assert "sentinel" not in hw
        assert "ticks" not in hw

        # Overwrite with original WATCHDOG and verify no stale hardware
        status = ops_dir / "watchdog-status.json"
        status.write_text(json.dumps(WATCHDOG))
        resp = client.get(f"{API}/system")
        system = resp.json()
        assert system["hardware"] is None


def test_system_hardware_nulls_after_replacement(ops_dir: Path) -> None:  # noqa: F811
    """After restoring original WATCHDOG, hardware is null and prior data not reused."""
    with ops_brain(ops_dir) as client:
        resp = client.get(f"{API}/system")
        assert resp.status_code == 200
        system = resp.json()
        assert system["hardware"] is None
        assert system["pressure_level"] == "warning"
        thermal = system["thermal"]
        assert thermal["state"]["label"] == "Serious"


def test_system_gpu_zero_stays_zero(ops_dir: Path) -> None:  # noqa: F811
    """Numeric 0 from the GPU stays 0."""
    now = datetime.now(UTC)
    hardware = {
        "sampled_at": now.isoformat(),
        "cpu_percent": 12.5,
        "gpu_percent": 0,
        "core_count": 18,
        "memory_used_bytes": 1024,
        "memory_total_bytes": 8192,
        "swap_used_bytes": 1024,
        "disk_total_bytes": 3000,
        "disk_free_bytes": 800,
        "simulated": True,
    }
    with ops_brain_with_hardware(ops_dir, hardware) as client:
        resp = client.get(f"{API}/system")
        assert resp.status_code == 200
        system = resp.json()
        hw = system["hardware"]
        assert hw is not None
        assert hw["gpu_percent"] == 0
