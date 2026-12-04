"""Brain's Updates page API (decision 225): the mock path, and the real one over the gate."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aiplatform.approval_gate.client import GateRefusedError
from control_center.backends.errors import RefusedError, StepUpRequiredError
from control_center.backends.gate.releases import FileReleases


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
    assert done["last_install"]["state"] == "installed"
    assert done["installed"] == commit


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
