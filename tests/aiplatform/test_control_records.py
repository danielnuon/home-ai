"""Gate-signed control records and the watchdog's inbox (spec 6.2, 12.4, 7.4)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform import control_records
from aiplatform.approval_gate.gate import GateError
from aiplatform.watchdog.control import ServiceState
from aiplatform.watchdog.records import RecordInbox
from aiplatform.watchdog.watchdog import Watchdog, WatchdogParts, WatchedService
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world


class Launchd:
    """Records restarts."""

    def __init__(self) -> None:
        """Nothing restarted yet."""
        self.restarted: list[str] = []

    def state(self, label: str) -> ServiceState | None:
        """Always running, never restarted by launchd."""
        del label
        return ServiceState(running=True, pid=1, runs=1)

    def restart(self, label: str) -> None:
        """Note the restart."""
        self.restarted.append(label)

    def stop(self, label: str) -> None:
        """Not used here."""
        del label


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's phone enrolled, writing records under `tmp_path/control`."""
    control = tmp_path / "control"
    control.mkdir()
    world = build_world(control)
    world.enroll_first_passkey()
    yield world


def watchdog(world: World, tmp_path: Path) -> tuple[Watchdog, Launchd, RecordingAudit]:
    """A watchdog reading the gate's control directory with the gate's public key."""
    key = tmp_path / "gate.pub"
    key.write_text(world.public_key)
    launchd, audit = Launchd(), RecordingAudit()
    parts = WatchdogParts(launchd, audit, tmp_path / "status.json")
    parts.inbox = RecordInbox(world.control_dir, key, tmp_path / "seen.json")
    parts.wall_clock = world.clock
    service = WatchedService(name="tool-server", label="com.aiplatform.tool-server")
    return Watchdog([service], parts), launchd, audit


def test_restart_needs_a_step_up_and_the_watchdog_acts_once(world: World, tmp_path: Path) -> None:
    """Spec 7.4: restarting a service is a passkey step-up and a signed record, acted on once."""
    with pytest.raises(GateError, match="step-up"):
        world.gate.control("restart_service", "tool-server", BRAIN)
    path = Path(world.gate.control("restart_service", "tool-server", world.brain()))
    copy = path.read_text()
    dog, launchd, _audit = watchdog(world, tmp_path)
    dog.tick()
    assert launchd.restarted == ["com.aiplatform.tool-server"]
    path.write_text(copy)  # someone copies the record back
    dog.tick()
    assert launchd.restarted == ["com.aiplatform.tool-server"]
    assert (world.control_dir / "rejected" / path.name).exists()


def test_tampered_unsigned_and_expired_records_are_rejected(world: World, tmp_path: Path) -> None:
    """A changed target, a record signed by another key, or an old record is never acted on."""
    path = Path(world.gate.control("restart_service", "tool-server", world.brain()))
    signed = json.loads(path.read_text())
    signed["record"]["target"] = "secrets-broker"
    path.write_text(json.dumps(signed))
    other_key, _ = control_records.new_signing_key()
    forged = control_records.sign_record(other_key, "restart_service", "tool-server", world.clock())
    control_records.write_record(world.control_dir, forged)
    Path(world.gate.control("restart_service", "tool-server", world.brain()))
    world.clock.now += control_records.RECORD_LIFETIME + 1
    dog, launchd, audit = watchdog(world, tmp_path)
    dog.tick()
    assert launchd.restarted == []
    reasons = sorted(e["detail"]["reason"] for e in audit.events if e["result"] == "rejected")
    assert reasons == ["bad signature", "bad signature", "expired"]


def test_watchdog_refuses_actions_off_its_list(world: World) -> None:
    """A valid record for an action the reader does not perform is refused."""
    signed = control_records.sign_record(
        world.secrets["gate.signing_key"], "end_image_mode", "mlx", world.clock()
    )
    with pytest.raises(control_records.RecordError, match="not on this reader's list"):
        control_records.verify_record(signed, world.public_key, {"restart_service"}, world.clock())


def test_a_restart_record_clears_a_crash_loop_stop(world: World, tmp_path: Path) -> None:
    """The Owner clears a breaker stop with a signed restart (spec 12.4)."""
    dog, launchd, _audit = watchdog(world, tmp_path)
    dog.tripped.add("tool-server")
    world.gate.control("restart_service", "tool-server", world.brain())
    dog.tick()
    assert "tool-server" not in dog.tripped
    assert launchd.restarted == ["com.aiplatform.tool-server"]
