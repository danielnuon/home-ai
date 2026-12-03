"""Watchdog: the crash-loop breaker stops a failing test service (spec 12.4; Phase 1 exit)."""

import json
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from aiplatform.watchdog.breaker import CrashLoopBreaker
from aiplatform.watchdog.control import ServiceState, parse_print
from aiplatform.watchdog.watchdog import Watchdog, WatchdogParts, WatchedService
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.supervisor import Supervisor

CRASHING = [sys.executable, "-c", "import sys; sys.exit(3)"]
STEADY = [sys.executable, "-c", "import time; time.sleep(60)"]
SERVICES = [
    WatchedService("crasher", "com.aiplatform.test-crasher"),
    WatchedService("steady", "com.aiplatform.test-steady"),
]


@pytest.fixture
def supervisor() -> Iterator[Supervisor]:
    """A crashing and a steady service, both kept alive like launchd's KeepAlive."""
    jobs = {"com.aiplatform.test-crasher": CRASHING, "com.aiplatform.test-steady": STEADY}
    supervisor = Supervisor(jobs)
    yield supervisor
    supervisor.shutdown()


def _tick_until(watchdog: Watchdog, done: Callable[[], bool], limit_s: float = 15.0) -> None:
    deadline = time.monotonic() + limit_s
    while not done() and time.monotonic() < deadline:
        watchdog.tick()
        time.sleep(0.05)


def test_a_crash_looping_service_is_stopped_and_stays_stopped(
    supervisor: Supervisor, audit: RecordingAudit, tmp_path: Path
) -> None:
    """Phase 1 exit: 5 restarts in 10 minutes stop the service, alert, and nothing restarts it."""
    status_path = tmp_path / "watchdog-status.json"
    watchdog = Watchdog(SERVICES, WatchdogParts(supervisor, audit, status_path))

    _tick_until(watchdog, lambda: "crasher" in watchdog.tripped)
    runs_at_stop = supervisor.jobs["com.aiplatform.test-crasher"].runs
    time.sleep(0.5)
    watchdog.tick()

    assert watchdog.tripped == {"crasher"}
    assert supervisor.jobs["com.aiplatform.test-crasher"].runs == runs_at_stop
    assert supervisor.state("com.aiplatform.test-steady") is not None
    assert [e["result"] for e in audit.events if e["event"] == "alert"] == ["crash_loop_stopped"]
    status = json.loads(status_path.read_text())
    assert status["services"]["crasher"]["state"] == "stopped_crash_loop"
    assert status["services"]["steady"]["state"] == "running"


def test_a_restarted_watchdog_keeps_a_tripped_service_stopped(
    audit: RecordingAudit, tmp_path: Path
) -> None:
    """12.4: the stop survives the watchdog's own restart; clearing it is the Owner's."""
    status_path = tmp_path / "watchdog-status.json"
    status_path.write_text(json.dumps({"tripped": ["crasher"]}))
    control = _FakeControl()

    Watchdog(SERVICES, WatchdogParts(control, audit, status_path)).tick()

    assert control.asked == ["com.aiplatform.test-steady"]


def test_restarts_spread_beyond_ten_minutes_do_not_trip() -> None:
    """12.4: the window is 10 minutes; four restarts per window never trip it."""
    breaker = CrashLoopBreaker()
    tripped = [breaker.record_restart("svc", at=minute * 60.0) for minute in range(0, 60, 3)]

    assert not any(tripped)
    assert breaker.record_restart("other", 0) is False


def test_three_failed_health_checks_restart_and_count(
    audit: RecordingAudit, tmp_path: Path
) -> None:
    """12.4: a running service failing its health endpoint is restarted and counted."""
    control = _FakeControl()
    service = WatchedService("gate", "com.aiplatform.gate", "http://127.0.0.1:8404/health")
    parts = WatchdogParts(control, audit, tmp_path / "s.json", probe=lambda _url: False)
    watchdog = Watchdog([service], parts)

    for _ in range(3):
        watchdog.tick()

    assert control.restarted == ["com.aiplatform.gate"]
    assert audit.events[-1]["result"] == "health_failed"


def test_launchctl_print_is_parsed_for_state_pid_and_runs() -> None:
    """5.4: the run count from ``launchctl print`` is how restarts by KeepAlive are seen."""
    text = "system/com.aiplatform.x = {\n\tstate = running\n\truns = 7\n\tpid = 4242\n}\n"

    assert parse_print(text) == ServiceState(running=True, pid=4242, runs=7)


class _FakeControl:
    def __init__(self) -> None:
        self.asked: list[str] = []
        self.restarted: list[str] = []

    def state(self, label: str) -> ServiceState | None:
        self.asked.append(label)
        return ServiceState(running=True, pid=1, runs=1)

    def restart(self, label: str) -> None:
        self.restarted.append(label)

    def stop(self, label: str) -> None:
        del label
