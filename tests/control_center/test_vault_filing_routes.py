"""Quick notes: the newest notes, filing one, and starting a job on notes (spec v2 8.1)."""

import dataclasses
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.backends import vault_client
from control_center.backends.job_outbox import JobOutbox
from control_center.backends.mock.vault_jobs import MockVaultJobs
from control_center.backends.vault_client import AivaultVault
from control_center.contract.vault import FileCaptureRequest, JobNote, JobStart
from control_center.routes.vault import start_job
from control_center.wiring import build_mock_backends
from tests.control_center.test_vault_routes import OWNER, make_config

API = "/api/v1"


def _capture(client: TestClient, **fields: str) -> str:
    body = {"area": "vehicles", "title": "Oil change", "text": "Oil change soon"} | fields
    rel = client.post(f"{API}/capture", json=body).json()["rel"]
    assert isinstance(rel, str)
    return rel


def _file(client: TestClient, note: str, **fields: str) -> Any:
    body = {"rel": note, "kind": "task", "area": "vehicles"} | fields
    return client.post(f"{API}/capture/file", json=body)


def test_a_capture_is_listed_with_its_class_and_area(client: TestClient) -> None:
    """The newest list has the capture; drafts are a list of their own."""
    rel = _capture(client)
    notes = client.get(f"{API}/vault-recent/captures").json()["notes"]
    assert [(n["rel"], n["cls"], n["area"], n["title"]) for n in notes] == [
        (rel, "internal", "vehicles", "Oil change")
    ]
    assert client.get(f"{API}/vault-recent/drafts").json() == {"notes": []}
    assert client.get(f"{API}/vault-recent/notes").status_code == 422


def test_a_filed_task_moves_and_shows_on_today(client: TestClient) -> None:
    """Filed as a task due today: listed on Today, and gone from the captures."""
    rel = _capture(client)
    today = datetime.now(UTC).date().isoformat()
    answer = _file(client, rel, due=today)
    assert answer.status_code == 200
    new = answer.json()["rel"]
    assert new == rel.replace("captures/", "notes/")
    due = client.get(f"{API}/vault-today").json()["due_soon"]
    assert new in [item["rel"] for item in due]
    assert client.get(f"{API}/vault-recent/captures").json() == {"notes": []}
    assert client.get(f"{API}/notes/internal/{rel}").status_code == 404


def test_a_project_goes_to_projects(client: TestClient) -> None:
    """A project has its own folder and is active."""
    new = _file(client, _capture(client), kind="project").json()["rel"]
    assert new.startswith("projects/")
    front = client.get(f"{API}/notes/internal/{new}").json()["front"]
    assert front == {"type": "project", "area": "vehicles", "status": "active"}


@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"kind": "idea"}, 422),
        ({"cls": "restricted"}, 422),
        ({"area": "Vehicles"}, 422),
        ({"due": "2026-02-30"}, 422),
        ({"rel": "captures/gone.md"}, 404),
    ],
)
def test_filing_checks_its_input(client: TestClient, fields: dict[str, str], status: int) -> None:
    """Bad fields never reach the vault; a missing note says so."""
    assert _file(client, _capture(client), **fields).status_code == status


@pytest.mark.parametrize(
    "fields",
    [
        {"area": "side-projects"},
        {"kind": "note", "due": "2026-12-24"},
        {"rel": "projects/roof-repair.md"},
    ],
)
def test_a_refused_filing_leaves_the_note(client: TestClient, fields: dict[str, str]) -> None:
    """Another class's area, a note with a date and a note that is not a capture are refused."""
    rel = _capture(client)
    refused = _file(client, rel, **fields)
    assert refused.json()["error"] == "refused"
    assert client.get(f"{API}/notes/internal/{rel}").status_code == 200


def test_starting_a_job(client: TestClient) -> None:
    """A summary is accepted; bad input is not; a summary or triage needs a note."""
    note = {"cls": "internal", "rel": "captures/a.md"}
    good = {"kind": "summarize", "title": "Roof", "instructions": "What is open?", "notes": [note]}
    answer = client.post(f"{API}/capture/jobs", json=good)
    assert answer.status_code == 202
    assert answer.json()["id"].startswith("job-")
    for bad in (
        {"kind": "code"},
        {"notes": [note | {"cls": "restricted"}]},
        {"notes": [note] * 21},
    ):
        assert client.post(f"{API}/capture/jobs", json=good | bad).status_code == 422
    for kind in ("triage", "summarize"):
        empty = client.post(f"{API}/capture/jobs", json=good | {"kind": kind, "notes": []})
        assert empty.json()["error"] == "refused"


def test_only_a_triage_is_told_the_internal_areas() -> None:
    """The areas of a public class never go to the job; other kinds get none."""
    backends, _ = build_mock_backends()
    jobs = MockVaultJobs()
    backends = dataclasses.replace(backends, vault_jobs=jobs)
    notes = [JobNote(cls="internal", rel="captures/a.md")]
    start_job(JobStart(kind="triage", notes=notes), backends)
    start_job(JobStart(kind="draft", title="a", instructions="b"), backends)
    assert [areas for _, areas in jobs.started] == [
        [("home-yard", "Home and yard"), ("vehicles", "Vehicles")],
        [],
    ]


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[dict[str, Any]]]:
    """What the client sends, with a stand-in answer: the service has no such operation yet."""
    sent: list[dict[str, Any]] = []

    def call(_path: Path, request: dict[str, Any], timeout: float) -> dict[str, Any]:
        _ = timeout
        sent.append(request)
        if request["op"] == "brain.recent":
            return {"ok": True, "notes": []}
        return {"ok": True, "rel": "notes/a.md", "cls": "internal", "change": "chg-1"}

    monkeypatch.setattr(vault_client, "call", call)
    yield sent


def test_the_client_sends_what_the_specs_say(asked: list[dict[str, Any]]) -> None:
    """The operations and fields of queue tasks nl2 and fc2; no date is an empty text."""
    client = AivaultVault(Path("/nonexistent"))
    assert client.recent("drafts").notes == []
    request = FileCaptureRequest(rel="captures/a.md", kind="task", area="home-yard")
    assert client.file_capture(request).rel == "notes/a.md"
    client.file_capture(request.model_copy(update={"due": date(2026, 12, 24)}))
    fields = {"cls": "internal", "rel": "captures/a.md", "kind": "task", "area": "home-yard"}
    assert asked == [
        {"op": "brain.recent", "folder": "drafts"},
        {"op": "brain.file", **fields, "due": ""},
        {"op": "brain.file", **fields, "due": "2026-12-24"},
    ]


def test_live_brain_holds_the_three_parts(tmp_path: Path) -> None:
    """The installed Brain answers not_built until the queue's half is merged."""
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        data="live",
        vault_socket=tmp_path / "absent.sock",
    )
    app = create_app(config)
    with TestClient(app, headers=OWNER) as client:
        answers = (
            client.get(f"{API}/vault-recent/captures"),
            client.post(f"{API}/capture/file", json={}),
            client.post(f"{API}/capture/jobs", json={}),
        )
        assert [(a.status_code, a.json()["error"]) for a in answers] == [(404, "not_built")] * 3
    backends, _ = build_mock_backends(tmp_path / "gate.sock", "standin", live=True)
    assert isinstance(backends.vault_jobs, JobOutbox)
