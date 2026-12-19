"""Brain's Updates page API (decision 225): the mock path, and the real one over the gate."""

import json
import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aiplatform.approval_gate.client import GateRefusedError
from control_center.backends.errors import RefusedError, StepUpRequiredError
from control_center.backends.gate.releases import FileReleases, install_progress
from control_center.backends.mock.releases import STEP_SECONDS, MockReleases
from control_center.events import EventBus


def test_mock_update_installs_with_the_virtual_passkey(client: TestClient) -> None:
    """Mock data has one update waiting; the passkey round installs it."""
    overview = client.get("/api/v1/updates").json()
    commit = overview["available"]["commit"]
    assert overview["available"]["services"] == ["Approval gate", "Brain"]
    wrong = client.post("/api/v1/updates/install", json={"commit": commit, "assertion": "x"})
    assert wrong.status_code == 403
    challenge = client.post("/api/v1/updates/challenge", json={"commit": commit}).json()
    done = client.post(
        "/api/v1/updates/install",
        json={"commit": commit, "assertion": f"virtual:{challenge['challenge']}"},
    ).json()
    assert done["available"] is None
    assert done["busy"] is True
    assert done["last_install"]["state"] == "installing"
    assert done["last_install"]["progress"]["step"] == 1
    assert done["last_install"]["progress"]["current"] == "Building the release"


def test_mock_install_steps_through_its_progress_and_ends_installed() -> None:
    """A mock install moves a step every few seconds, then reports installed (decision 228)."""
    now = [1000.0]
    releases = MockReleases(EventBus(), clock=lambda: now[0])
    commit = releases.overview().available.commit  # type: ignore[union-attr]
    challenge = releases.challenge(commit).challenge
    seen = []
    releases.install(commit, f"virtual:{challenge}")
    for _ in range(3):
        last = releases.overview().last_install
        assert last is not None and last.progress is not None
        seen.append((last.progress.step, last.progress.total, last.progress.current))
        now[0] += STEP_SECONDS
    assert seen == [
        (1, 3, "Building the release"),
        (2, 3, "Restarting Approval gate, Brain"),
        (3, 3, "Checking Approval gate, Brain"),
    ]
    done = releases.overview()
    assert done.last_install is not None and done.last_install.state == "installed"
    assert done.installed == commit and done.installed_version == "2026.12.4"
    assert done.busy is False


STATUS = {
    "state": "installing",
    "commit": "c" * 40,
    "updated_at": 100.0,
    "services": ["Audit logger", "Brain", "Approval gate", "Scheduler"],
}


def test_install_progress_lists_every_step_in_phase_order() -> None:
    """Build, then each affected phase's restart and check, with the running one marked."""
    progress = install_progress(
        STATUS,
        {
            "release": "c" * 12,
            "step": 4,
            "total": 7,
            "kind": "install",
            "phase": 4,
            "updated_at": 101,
        },
    )
    assert progress is not None
    assert progress.current == "Restarting Approval gate, Brain"
    assert [(s.label, s.state) for s in progress.steps] == [
        ("Building the release", "done"),
        ("Restarting Audit logger", "done"),
        ("Checking Audit logger", "done"),
        ("Restarting Approval gate, Brain", "running"),
        ("Checking Approval gate, Brain", "waiting"),
        ("Restarting Scheduler", "waiting"),
        ("Checking Scheduler", "waiting"),
    ]


@pytest.mark.parametrize(
    "progress",
    [
        {},
        {"release": "d" * 12, "step": 1, "total": 3, "kind": "build", "updated_at": 101},
        {"release": "c" * 12, "step": 1, "total": 3, "kind": "build", "updated_at": 50},
        {"release": "c" * 12, "step": 4, "total": 3, "kind": "build", "updated_at": 101},
        {"release": "c" * 12, "step": "x", "total": 3, "kind": "build", "updated_at": 101},
    ],
)
def test_install_progress_ignores_another_install_or_a_bad_file(progress: dict[str, Any]) -> None:
    """Another commit's file, one older than this install, or a malformed one shows nothing."""
    assert install_progress(STATUS, progress) is None


def test_rollback_progress_has_a_label_but_no_step_list() -> None:
    """A rollback is one step; the planned list does not apply."""
    progress = install_progress(
        STATUS,
        {"release": "c" * 12, "step": 1, "total": 1, "kind": "rollback", "updated_at": 101},
    )
    assert progress is not None and progress.steps == []
    assert progress.current == "Putting the previous release back"


def test_file_releases_reads_the_progress_beside_the_status(tmp_path: Path) -> None:
    """Brain shows the installer's progress only while the applier says it is installing."""
    status, progress = tmp_path / "status.json", tmp_path / "progress.json"
    status.write_text(json.dumps(STATUS))
    progress.write_text(
        json.dumps(
            {
                "release": "c" * 12,
                "step": 2,
                "total": 7,
                "kind": "install",
                "phase": 1,
                "updated_at": 101,
            }
        )
    )
    releases = FileReleases(FakeGate(), tmp_path / "a.json", status)  # type: ignore[arg-type]
    os.utime(progress, ns=(1, 1))
    before = releases.fingerprint()
    last = releases.overview().last_install
    assert last is not None and last.progress is not None and last.progress.step == 2
    progress.write_text(
        json.dumps(
            {
                "release": "c" * 12,
                "step": 3,
                "total": 7,
                "kind": "check",
                "phase": 1,
                "updated_at": 102,
            }
        )
    )
    assert releases.fingerprint() != before
    status.write_text(json.dumps({**STATUS, "state": "installed"}))
    last = releases.overview().last_install
    assert last is not None and last.progress is None


class FakeGate:
    """Answers the two release ops the way the gate does."""

    def __init__(self, refuse: str | None = None) -> None:
        """Refuse with `refuse` as the code, when given."""
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.refuse = refuse

    def call(self, op: str, **fields: Any) -> Any:
        """Record the call and answer it."""
        self.calls.append((op, fields))
        if self.refuse:
            raise GateRefusedError(self.refuse, "no")
        if op == "release_options":
            return {"public_key": {"challenge": "c1"}, "descriptor": {}}
        return {"record": "r1", "commit": fields.get("commit_hint", "b" * 40)}


def write_available(path: Path, *, desk: bool = False) -> None:
    """The watcher's file with one update waiting."""
    path.write_text(
        json.dumps(
            {
                "checked_at": 10.0,
                "installed": "a" * 40,
                "latest": "b" * 40,
                "error": None,
                "update": {
                    "commit": "b" * 40,
                    "behind": 1,
                    "changes": [{"commit": "b" * 40, "title": "Fix", "number": 5}],
                    "files": 2,
                    "services": ["com.aiplatform.brain"],
                    "service_names": ["Brain"],
                    "desk_only": ["It changes x."] if desk else [],
                },
            }
        )
    )


def test_file_releases_reads_the_watcher_and_queues_an_install(tmp_path: Path) -> None:
    """The real backend shows the watcher's update and passes the passkey to the gate."""
    available, status = tmp_path / "available.json", tmp_path / "status.json"
    write_available(available)
    gate = FakeGate()
    releases = FileReleases(gate, available, status, clock=lambda: 100.0)  # type: ignore[arg-type]
    overview = releases.overview()
    assert overview.available is not None
    assert overview.available.services == ["Brain"]
    challenge = releases.challenge("b" * 40)
    assert challenge.challenge == "c1"
    assert gate.calls[0] == ("release_options", {"commit": "b" * 40, "from_commit": "a" * 40})
    answer = json.dumps({"id": "cred", "response": {"clientDataJSON": "x"}})
    queued = releases.install("b" * 40, answer)
    assert queued.busy and queued.last_install and queued.last_install.state == "queued"
    status.write_text(json.dumps({"state": "installed", "commit": "b" * 40, "updated_at": 101.0}))
    after = releases.overview()
    assert after.busy is False
    assert after.available is None


def test_file_releases_refuses_desk_updates_and_bad_passkeys(tmp_path: Path) -> None:
    """A desk-only update cannot be approved; a refused passkey asks again."""
    available = tmp_path / "available.json"
    write_available(available, desk=True)
    releases = FileReleases(FakeGate(), available, tmp_path / "s.json")  # type: ignore[arg-type]
    with pytest.raises(RefusedError, match="needs the desk"):
        releases.challenge("b" * 40)
    write_available(available)
    refusing = FileReleases(  # type: ignore[arg-type]
        FakeGate("step_up_refused"), available, tmp_path / "s.json"
    )
    with pytest.raises(StepUpRequiredError):
        refusing.install("b" * 40, json.dumps({"id": "c", "response": {}}))
