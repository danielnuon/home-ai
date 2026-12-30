"""Watchdog: optional sensors cannot interrupt the normal watchdog (HW9).

Tests that _read_host delegates to read_all then optionally sample_host, patching both
with deterministic fakes so normal Readings survive when sample_host raises, and that
an exception in read_all propagates without attempting sample_host.
"""

from pathlib import Path

import pytest

import aiplatform.watchdog.__main__ as cli
from aiplatform.operations.sensors import Readings


def _make_readings(
    memory: str = "warning",
    swap_gb: float = 1.5,
    thermal: str = "serious",
    drive: bool = True,
    socket: bool = True,
    extra: dict[str, str] | None = None,
) -> Readings:
    """Build a Readings with distinct test values."""
    drives: tuple = ()
    if drive:
        from aiplatform.operations.sensors import Drive

        drives = (
            Drive(id="internal", name="Internal SSD", used_pct=50.0, free_gb=100.0, size_gb=200.0),
        )
    return Readings(
        memory=memory,
        swap_gb=swap_gb,
        thermal=thermal,
        drives=drives,
        owner_session=True,
        drive_mounted=drive,
        colima_up=socket,
        gate_up=socket,
        internet_up=socket,
        extra=extra or {},
    )


class TestReadHostNormalSurvives:
    """Normal Readings survive when sample_host raises RuntimeError."""

    def test_normal_readings_survive_when_sample_raises(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """sample_host RuntimeError does not corrupt normal Readings and sentinel is absent from caplog."""
        expected = _make_readings(
            memory="warning", swap_gb=2.0, thermal="critical", drive=True, socket=True
        )
        sentinel = RuntimeError("synthetic sentinel")

        original_read_all = cli.read_all
        original_sample_host = getattr(cli, "sample_host", None)

        cli.read_all = lambda owner, gate_socket, docker_socket: expected
        cli.sample_host = lambda: (_ for _ in ()).throw(sentinel)

        try:
            result = cli._read_host("owner", Path("/gate.sock"), Path("/docker.sock"))
            assert result is expected
            assert result.memory == "warning"
            assert result.swap_gb == 2.0
            assert result.thermal == "critical"
            assert str(sentinel) not in caplog.text
        finally:
            cli.read_all = original_read_all
            if original_sample_host is not None:
                cli.sample_host = original_sample_host
            else:
                delattr(cli, "sample_host")


class TestReadHostHardwareAbsent:
    """Hardware absent: sample_host raises and Readings still returned."""

    def test_hardware_absent_returns_readings(self) -> None:
        """When sample_host raises, Readings is still returned unchanged."""
        expected = _make_readings(
            memory="warning", swap_gb=0.5, thermal="nominal", drive=False, socket=False
        )
        sentinel = RuntimeError("no hardware")

        original_read_all = cli.read_all
        original_sample_host = getattr(cli, "sample_host", None)

        cli.read_all = lambda owner, gate_socket, docker_socket: expected
        cli.sample_host = lambda: (_ for _ in ()).throw(sentinel)

        try:
            result = cli._read_host("owner", Path("/gate.sock"), Path("/docker.sock"))
            assert result is expected
            assert result.drive_mounted is False
            assert result.colima_up is False
            assert result.gate_up is False
        finally:
            cli.read_all = original_read_all
            if original_sample_host is not None:
                cli.sample_host = original_sample_host
            else:
                delattr(cli, "sample_host")


class TestReadHostArgumentsUnchanged:
    """Original arguments passed unchanged to read_all."""

    def test_arguments_passed_unchanged(self) -> None:
        """read_all receives the exact arguments _read_host was given."""
        captured: dict = {}
        expected = _make_readings()
        sentinel = RuntimeError("synthetic")

        original_read_all = cli.read_all
        original_sample_host = getattr(cli, "sample_host", None)

        def track_read_all(owner: str, gate_socket: Path, docker_socket: Path) -> Readings:
            captured["owner"] = owner
            captured["gate_socket"] = gate_socket
            captured["docker_socket"] = docker_socket
            return expected

        cli.read_all = track_read_all
        cli.sample_host = lambda: (_ for _ in ()).throw(sentinel)

        try:
            owner_arg = "testowner"
            gate_arg = Path("/custom/gate.sock")
            docker_arg = Path("/custom/docker.sock")
            cli._read_host(owner_arg, gate_arg, docker_arg)
            assert captured["owner"] == owner_arg
            assert captured["gate_socket"] == gate_arg
            assert captured["docker_socket"] == docker_arg
        finally:
            cli.read_all = original_read_all
            if original_sample_host is not None:
                cli.sample_host = original_sample_host
            else:
                delattr(cli, "sample_host")


class TestReadHostReadAllException:
    """Exception in read_all propagates and sample_host is never attempted."""

    def test_read_all_exception_propagates(self) -> None:
        """An exception in read_all propagates and sample_host is never called."""
        read_all_called = [False]
        sample_host_called = [False]
        sentinel = RuntimeError("read_all failed")

        original_read_all = cli.read_all
        original_sample_host = getattr(cli, "sample_host", None)

        def failing_read_all(owner: str, gate_socket: Path, docker_socket: Path) -> Readings:
            read_all_called[0] = True
            raise sentinel

        def tracking_sample_host() -> None:
            sample_host_called[0] = True

        cli.read_all = failing_read_all
        cli.sample_host = tracking_sample_host

        try:
            with pytest.raises(RuntimeError, match="read_all failed"):
                cli._read_host("owner", Path("/gate.sock"), Path("/docker.sock"))
            assert read_all_called[0] is True
            assert sample_host_called[0] is False
        finally:
            cli.read_all = original_read_all
            if original_sample_host is not None:
                cli.sample_host = original_sample_host
            else:
                delattr(cli, "sample_host")


class TestReadHostSampleSuccess:
    """On success, sample_host returns HostSample and hardware field is set."""

    def test_sample_host_success_sets_hardware(self) -> None:
        """When sample_host succeeds, hardware equals the HostSample and no other field changed."""
        expected = _make_readings(
            memory="warning",
            swap_gb=3.0,
            thermal="serious",
            drive=True,
            socket=True,
            extra={"key": "value"},
        )

        from aiplatform.operations.mini_usage import HostSample

        host_sample = HostSample(core_count=18, gpu_percent=0.0)

        original_read_all = cli.read_all
        original_sample_host = getattr(cli, "sample_host", None)

        cli.read_all = lambda owner, gate_socket, docker_socket: expected
        cli.sample_host = lambda: host_sample

        try:
            result = cli._read_host("owner", Path("/gate.sock"), Path("/docker.sock"))
            assert result.hardware is host_sample
            assert result.memory == "warning"
            assert result.swap_gb == 3.0
            assert result.thermal == "serious"
            assert result.extra == {"key": "value"}
        finally:
            cli.read_all = original_read_all
            if original_sample_host is not None:
                cli.sample_host = original_sample_host
            else:
                delattr(cli, "sample_host")
