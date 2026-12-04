"""Phase 8 exit criteria on test data.

Degraded modes entered and cleared, the heartbeat and its fail signal against a local mock
endpoint (OI-14), and the resource controls (8.11).
"""

import http.server
import json
import threading
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from aiplatform.operations import resources
from aiplatform.operations.heartbeat import Heartbeat
from aiplatform.operations.modes import BY_ID, CATALOG
from aiplatform.operations.monitor import Monitor, MonitorConfig
from aiplatform.operations.sensors import Drive, Readings
from aiplatform.watchdog.control import ServiceState
from aiplatform.watchdog.watchdog import Watchdog, WatchdogParts
from tests.aiplatform.conftest import RecordingAudit

T0 = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)
HEALTHY = Readings(
    memory="normal",
    thermal="nominal",
    drives=(Drive("internal", "Internal SSD", 40.0, 300.0, 500.0),),
    owner_session=True,
    colima_up=True,
    gate_up=True,
    internet_up=True,
)


class MockMonitor(http.server.BaseHTTPRequestHandler):
    """A local stand-in for the Healthchecks.io check: records each ping path."""

    pings: list[str]

    def do_GET(self) -> None:
        """Record the path and answer 200."""
        self.pings.append(self.path)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        """Stay quiet."""


@pytest.fixture
def mock_check() -> Iterator[tuple[str, list[str]]]:
    """A mock check on 127.0.0.1 and the pings it received."""
    pings: list[str] = []
    handler = type("Handler", (MockMonitor,), {"pings": pings})
    server = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/ping/check-1", pings
    server.shutdown()


def _monitor(url: str | None = None) -> Monitor:
    return Monitor(RecordingAudit(), Heartbeat(lambda: url))


def test_every_detected_mode_is_entered_and_cleared() -> None:
    """Each condition in 12.3 the watchdog detects enters its mode, and clears when it ends."""
    monitor = _monitor()
    monitor.config = MonitorConfig(expect_drive=True)
    bad = Readings(
        memory="critical",
        thermal="nominal",
        drives=(Drive("internal", "Internal SSD", 96.0, 20.0, 500.0),),
        owner_session=False,
        drive_mounted=False,
        colima_up=False,
        gate_up=False,
        internet_up=False,
    )
    monitor.tick(bad, T0)
    monitor.tick(bad, T0 + timedelta(minutes=16))
    entered = set(monitor.degraded.active)
    assert entered == {
        "memory_critical",
        "disk_filling",
        "disk_hold",
        "disk_critical",
        "no_owner_session",
        "drive_missing",
        "colima_down",
        "gate_down",
        "off_grid",
    }
    monitor.tick(replace(HEALTHY, drive_mounted=True), T0 + timedelta(minutes=17))
    assert monitor.degraded.active == {}
    events = [e for e in monitor.audit.events if e["event"] == "degraded_mode"]  # type: ignore[attr-defined]
    assert {e["target"] for e in events if e["result"] == "entered"} == entered
    assert {e["target"] for e in events if e["result"] == "cleared"} == entered


def test_drilled_modes_stay_until_cleared_by_hand(tmp_path: Path) -> None:
    """Every mode in 12.3 can be drilled from the desk; a healthy reading doesn't end a drill."""
    drills = tmp_path / "drills.json"
    monitor = _monitor()
    watchdog = Watchdog(
        [],
        WatchdogParts(
            control=_NoControl(),
            audit=RecordingAudit(),
            status_path=tmp_path / "status.json",
            monitor=monitor,
            readings=lambda: HEALTHY,
            drills_path=drills,
        ),
    )
    every = [m.id for m in CATALOG]
    drills.write_text(json.dumps(dict.fromkeys(every, True)))
    watchdog.tick()
    status = json.loads((tmp_path / "status.json").read_text())["operations"]
    assert set(status["degraded"]) == set(every)
    assert all(entry["drill"] for entry in status["degraded"].values())
    assert status["paused_classes"]["maintenance"]
    watchdog.tick()
    assert set(monitor.degraded.active) == set(every)
    drills.write_text(json.dumps(dict.fromkeys(every, False)))
    watchdog.tick()
    assert monitor.degraded.active == {}


def test_a_restarted_watchdog_keeps_a_drill_in_force(tmp_path: Path) -> None:
    """The modes in force are read back from the status file at start."""
    status = tmp_path / "status.json"
    status.write_text(
        json.dumps({"operations": {"degraded": {"colima_down": {"since": "x", "drill": True}}}})
    )
    monitor = _monitor()
    Watchdog([], WatchdogParts(_NoControl(), RecordingAudit(), status, monitor=monitor))
    assert monitor.degraded.active["colima_down"].drill


class _NoControl:
    def state(self, _label: str) -> ServiceState | None:
        return None

    def restart(self, _label: str) -> None:
        return None

    def stop(self, _label: str) -> None:
        return None


def test_heartbeat_pings_every_five_minutes_and_sends_fail_when_the_gate_is_down(
    mock_check: tuple[str, list[str]],
) -> None:
    """The check gets a plain ping every 5 minutes, and /fail while the gate is down (12.4)."""
    url, pings = mock_check
    monitor = _monitor(url)
    monitor.tick(HEALTHY, T0)
    monitor.tick(HEALTHY, T0 + timedelta(minutes=2))
    monitor.tick(replace(HEALTHY, gate_up=False), T0 + timedelta(minutes=5))
    assert pings == ["/ping/check-1", "/ping/check-1/fail"]
    assert monitor.heartbeat.last_signal == "fail_sent"


def test_heartbeat_without_a_url_reports_not_set_up_and_refuses_other_hosts() -> None:
    """No ping URL yet (OI-14) shows as not set up; a URL that isn't the check is never pinged."""
    called: list[str] = []
    beat = Heartbeat(lambda: None, get=lambda u: bool(called.append(u)))
    assert beat.ping(T0, healthy=True) == "not_set_up"
    beat = Heartbeat(lambda: "https://example.com/steal", get=lambda u: bool(called.append(u)))
    assert beat.ping(T0, healthy=True) == "not_set_up"
    assert called == []
    uuid = "https://hc-ping.com/0f6a5c5e-1c2d-4b8e-9f3a-2a7d4e6b8c10"
    beat = Heartbeat(lambda: uuid, get=lambda u: bool(called.append(u)))
    assert beat.ping(T0, healthy=True) == "unreachable"
    assert called == [uuid]


def test_the_heartbeat_switch_turns_pings_off() -> None:
    """With heartbeat.enabled off the monitor never pings."""
    called: list[str] = []
    beat = Heartbeat(lambda: "http://127.0.0.1:9/x", get=lambda u: bool(called.append(u)))
    monitor = Monitor(RecordingAudit(), beat, MonitorConfig(heartbeat_enabled=lambda: False))
    monitor.tick(HEALTHY, T0)
    assert called == []


def test_the_thermal_ladder_steps_after_two_minutes_and_unwinds_after_ten() -> None:
    """Serious held 2 min applies; critical then applies; calm 10 min unwinds one step each."""
    ladder = resources.ThermalLadder()
    assert ladder.observe("serious", T0) == "nominal"
    assert ladder.observe("serious", T0 + timedelta(minutes=2)) == "serious"
    ladder.observe("critical", T0 + timedelta(minutes=3))
    assert ladder.observe("critical", T0 + timedelta(minutes=5)) == "critical"
    ladder.observe("fair", T0 + timedelta(minutes=6))
    assert ladder.observe("fair", T0 + timedelta(minutes=15)) == "critical"
    assert ladder.observe("nominal", T0 + timedelta(minutes=16)) == "serious"
    assert ladder.observe("nominal", T0 + timedelta(minutes=26)) == "nominal"
    assert ladder.serious_minutes[T0.date().isoformat()] > 0


def test_a_short_spike_takes_no_step() -> None:
    """A serious reading that lasts under 2 minutes changes nothing."""
    ladder = resources.ThermalLadder()
    ladder.observe("serious", T0)
    ladder.observe("nominal", T0 + timedelta(minutes=1))
    assert ladder.observe("serious", T0 + timedelta(minutes=2)) == "nominal"


def test_thermal_serious_pauses_only_the_8_11_4_jobs() -> None:
    """At serious, background, selector and document batches pause; development does not."""
    pauses = BY_ID["thermal_serious"].pauses
    assert pauses == {"background", "selector", "personal_batch"}
    assert "engineering" not in pauses
    assert "engineering" in BY_ID["thermal_critical"].pauses


def test_disk_thresholds_and_the_development_floor() -> None:
    """75% prunes, 85/90/95 enter their modes, and bulk writes stop at the 200GB floor."""
    assert resources.needs_prune([76.0])
    assert not resources.needs_prune([74.9])
    assert resources.disk_modes([91.0]) == {
        "disk_filling": True,
        "disk_hold": True,
        "disk_critical": False,
    }
    assert "background" not in BY_ID["disk_critical"].pauses  # backups continue
    assert resources.bulk_write_allowed(free_gb=260, size_gb=50, floor_gb=200)
    assert not resources.bulk_write_allowed(free_gb=240, size_gb=50, floor_gb=200)
    assert resources.next_disk_action(80) == "alerts and pauses downloads at 85%"


def test_desk_mode_is_proposed_after_five_minutes_and_ends_after_four_idle_hours() -> None:
    """8.11.2: above 8GB for 5 minutes proposes; 4 hours without desk activity ends it."""
    desk = resources.DeskMode()
    assert not desk.propose(9.0, T0)
    assert not desk.propose(7.0, T0 + timedelta(minutes=3))
    assert not desk.propose(9.0, T0 + timedelta(minutes=4))
    assert desk.propose(9.0, T0 + timedelta(minutes=9))
    desk.on = True
    assert not desk.should_end(timedelta(hours=3))
    assert desk.should_end(timedelta(hours=4))


def test_model_time_counts_engineering_against_the_floor() -> None:
    """Engineering's share leaves out Owner chat and gate reviews and old calls."""

    def call(role: str, ms: float, hours_ago: float = 1) -> dict[str, object]:
        when = (T0 - timedelta(hours=hours_ago)).isoformat()
        return {"time": when, "role": role, "prefill_ms": 0, "decode_ms": ms}

    calls = [
        call("ENG-1", 30_000),
        call("PO-1", 70_000),
        call("lead:atlas", 500_000),
        call("ENG-1", 900_000, hours_ago=30),
    ]
    share = resources.model_time(calls, T0)
    assert share.share_pct == 30
    assert share.at_risk
    assert resources.model_time([], T0).share_pct == 100
