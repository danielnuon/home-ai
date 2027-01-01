"""Verify watchdog passes its interval into MonitorConfig."""

from types import SimpleNamespace

import pytest

from aiplatform.watchdog.__main__ import main
from tests.aiplatform.conftest import RecordingAudit


class SentinelError(Exception):
    """Raised by the fake watchdog factory after recording parts."""


def _patch_main(monkeypatch, tmp_path):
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
    captured = {"kw": {}}

    def _track_config(**kw):
        captured["kw"] = kw
        return SimpleNamespace(**kw)

    def _fake_watchdog(svcs, parts):
        raise SentinelError("fake stop")

    M = "aiplatform.watchdog.__main__"
    monkeypatch.setattr(f"{M}.WatchdogParts", lambda *a, **kw: fake_parts)
    monkeypatch.setattr(f"{M}.RecordInbox", lambda *a, **kw: None)
    monkeypatch.setattr(f"{M}.GateClient", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(f"{M}.Monitor", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(f"{M}.MonitorConfig", _track_config)
    monkeypatch.setattr(f"{M}.Heartbeat", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(f"{M}.load_services", lambda p: [])
    monkeypatch.setattr(f"{M}.Watchdog", _fake_watchdog)
    monkeypatch.setattr(f"{M}.get_secret", lambda *a: None)
    monkeypatch.setattr(f"{M}._switch_on", lambda *a: True)
    return captured


def test_default_interval_passes_20_0(monkeypatch, tmp_path):
    """With no --interval, main passes 20.0 into MonitorConfig."""
    captured = _patch_main(monkeypatch, tmp_path)
    with pytest.raises(SentinelError, match="fake stop"):
        main([])
    assert captured["kw"]["interval_s"] == 20.0


def test_explicit_interval_passes_12_5(monkeypatch, tmp_path):
    """With --interval 12.5, main passes 12.5 into MonitorConfig."""
    captured = _patch_main(monkeypatch, tmp_path)
    with pytest.raises(SentinelError, match="fake stop"):
        main(["--interval", "12.5"])
    assert captured["kw"]["interval_s"] == 12.5
