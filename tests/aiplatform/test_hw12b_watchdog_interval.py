"""Verify watchdog passes its interval into MonitorConfig."""

from pathlib import Path
from types import SimpleNamespace
from typing import Never

import pytest

from aiplatform.operations.monitor import Monitor, MonitorConfig
from aiplatform.watchdog.__main__ import main
from tests.aiplatform.conftest import RecordingAudit


class SentinelError(Exception):
    """Raised by the fake watchdog factory after recording parts."""


def _patch_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, dict[str, float]]:
    """Replace all external boundaries in the __main__ namespace."""
    audit = RecordingAudit()
    fake_parts = SimpleNamespace(
        control=None,
        audit=audit,
        status_path=tmp_path / "s.json",
        inbox=None,
        monitor=None,
        readings=lambda: None,
        drills_path=tmp_path / "d.json",
    )
    captured: dict[str, dict[str, float]] = {"kw": {}}

    def _fake_watchdog(svcs: object, parts: SimpleNamespace) -> Never:
        assert isinstance(parts.monitor, Monitor)
        assert isinstance(parts.monitor.config, MonitorConfig)
        captured["kw"]["interval_s"] = parts.monitor.config.interval_s
        raise SentinelError("fake stop")

    M = "aiplatform.watchdog.__main__"
    monkeypatch.setattr(f"{M}.WatchdogParts", lambda *a, **kw: fake_parts)
    monkeypatch.setattr(f"{M}.RecordInbox", lambda *a, **kw: None)
    monkeypatch.setattr(f"{M}.GateClient", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(f"{M}.Heartbeat", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(f"{M}.load_services", lambda p: [])
    monkeypatch.setattr(f"{M}.Watchdog", _fake_watchdog)
    monkeypatch.setattr(f"{M}.get_secret", lambda *a: None)
    monkeypatch.setattr(f"{M}._switch_on", lambda *a: True)
    return captured


def test_default_interval_passes_20_0(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """With no --interval, main passes 20.0 into MonitorConfig."""
    captured = _patch_main(monkeypatch, tmp_path)
    with pytest.raises(SentinelError, match="fake stop"):
        main([])
    assert captured["kw"]["interval_s"] == 20.0


def test_explicit_interval_passes_12_5(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """With --interval 12.5, main passes 12.5 into MonitorConfig."""
    captured = _patch_main(monkeypatch, tmp_path)
    with pytest.raises(SentinelError, match="fake stop"):
        main(["--interval", "12.5"])
    assert captured["kw"]["interval_s"] == 12.5
