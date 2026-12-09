"""Tests for sensors module (spec 12.4)."""

import os
import shutil
import socket
import tempfile
from pathlib import Path

import pytest

from aiplatform.operations import sensors

REAL_RUN = sensors._run
"""The module's own command runner, kept before the autouse fixture replaces it."""


@pytest.fixture(autouse=True)
def _patch_run(monkeypatch):
    """Default: _run returns empty string."""
    monkeypatch.setattr(sensors, "_run", lambda *cmd: "")


class TestMemoryLevel:
    """Tests for memory_level()."""

    @pytest.mark.parametrize(
        "output, expected",
        [
            ("1\n", "normal"),
            ("2", "warning"),
            ("4", "critical"),
            ("3", "unknown"),
            ("", "unknown"),
            ("abc", "unknown"),
        ],
    )
    def test_memory_level(self, monkeypatch, output, expected) -> None:
        """Parametrized memory_level tests."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: output)
        assert sensors.memory_level() == expected


class TestSwapGb:
    """Tests for swap_gb()."""

    def test_swap_gb_normal(self, monkeypatch) -> None:
        """Swap with used=3072M gives 3.0 GB (MB divided by 1024)."""
        monkeypatch.setattr(
            sensors,
            "_run",
            lambda *cmd: "total = 4096.00M  used = 3072.00M  free = 1024.00M  (encrypted)",
        )
        assert sensors.swap_gb() == 3.0

    def test_swap_gb_no_used(self, monkeypatch) -> None:
        """Swap text without used gives 0.0."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "some text without used")
        assert sensors.swap_gb() == 0.0


class TestThermalState:
    """Tests for thermal_state()."""

    def test_thermal_serious(self, monkeypatch) -> None:
        """Thermal warning level: serious gives serious."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "Thermal warning level: serious")
        assert sensors.thermal_state() == "serious"

    def test_thermal_nominal(self, monkeypatch) -> None:
        """No thermal warning level recorded gives nominal."""
        monkeypatch.setattr(
            sensors,
            "_run",
            lambda *cmd: "Note: No thermal warning level has been recorded",
        )
        assert sensors.thermal_state() == "nominal"

    def test_thermal_any_case(self, monkeypatch) -> None:
        """The level is read whatever its case."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "THERMAL WARNING LEVEL: Critical")
        assert sensors.thermal_state() == "critical"

    def test_thermal_hot(self, monkeypatch) -> None:
        """level: hot gives unknown."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "level: hot")
        assert sensors.thermal_state() == "unknown"

    def test_thermal_empty(self, monkeypatch) -> None:
        """Empty output gives unknown."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "")
        assert sensors.thermal_state() == "unknown"


class TestRun:
    """Tests for _run()."""

    def test_run_nonexistent(self) -> None:
        """_run returns empty for a command that does not exist."""
        assert REAL_RUN("/nonexistent/cmd") == ""


class TestDriveUse:
    """Tests for drive_use()."""

    def test_drive_use_basic(self, tmp_path, monkeypatch) -> None:
        """drive_use returns Drive with id, name and valid used_pct."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "")
        drive = sensors.drive_use("id1", "Name1", tmp_path)
        assert drive is not None
        assert drive.id == "id1"
        assert drive.name == "Name1"
        assert 0 <= drive.used_pct <= 100

    def test_drive_use_monkeypatched(self, tmp_path, monkeypatch) -> None:
        """Monkeypatched disk_usage gives correct used_pct, free_gb, size_gb."""
        usage = shutil._ntuple_diskusage(total=100 * 1024**3, used=25 * 1024**3, free=75 * 1024**3)
        monkeypatch.setattr(shutil, "disk_usage", lambda *a: usage)
        drive = sensors.drive_use("id1", "Name1", tmp_path)
        assert drive.used_pct == 25.0
        assert drive.free_gb == 75.0
        assert drive.size_gb == 100.0

    def test_drive_use_missing_path(self, monkeypatch) -> None:
        """Missing path gives None."""
        monkeypatch.setattr(sensors, "_run", lambda *cmd: "")
        drive = sensors.drive_use("id1", "Name1", Path("/nonexistent/path"))
        assert drive is None


class TestSocketAnswers:
    """Tests for socket_answers()."""

    def test_socket_no_socket(self, tmp_path) -> None:
        """No socket at path gives False."""
        path = tmp_path / "no_socket"
        assert sensors.socket_answers(path) is False

    def test_socket_listening(self, tmp_path) -> None:
        """Listening Unix socket gives True."""
        d = tempfile.mkdtemp(dir="/tmp")
        sock_path = os.path.join(d, "s")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(sock_path)
        sock.listen(1)
        assert sensors.socket_answers(Path(sock_path)) is True
        sock.close()
        os.unlink(sock_path)
        os.rmdir(d)


class TestInternetUp:
    """Tests for internet_up()."""

    def test_internet_up_empty_hosts(self, monkeypatch) -> None:
        """Empty hosts gives False."""
        monkeypatch.setattr(sensors, "INTERNET_CHECK_HOSTS", ())
        assert sensors.internet_up() is False


class TestReadAll:
    """Tests for read_all()."""

    def test_read_all(self, tmp_path, monkeypatch) -> None:
        """read_all returns Readings with all expected values."""
        gate = tmp_path / "gate.sock"
        docker = tmp_path / "docker.sock"

        def fake_run(*cmd):
            return ""

        monkeypatch.setattr(sensors, "_run", fake_run)
        monkeypatch.setattr(sensors, "memory_level", lambda: "normal")
        monkeypatch.setattr(sensors, "swap_gb", lambda: 1.5)
        monkeypatch.setattr(sensors, "thermal_state", lambda: "nominal")
        monkeypatch.setattr(sensors, "owner_session", lambda owner: False)
        monkeypatch.setattr(sensors, "socket_answers", lambda p: False)
        monkeypatch.setattr(sensors, "internet_up", lambda: False)
        monkeypatch.setattr(os.path, "ismount", lambda p: False)

        readings = sensors.read_all("user", gate, docker)

        assert readings.memory == "normal"
        assert readings.swap_gb == 1.5
        assert readings.thermal == "nominal"
        assert readings.drive_mounted is False
        assert len(readings.drives) == 1
        assert readings.drives[0].id == "internal"
        assert readings.colima_up is None
        assert readings.owner_session is False
        assert readings.internet_up is False
