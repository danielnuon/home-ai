"""Decisions view and Personas page (decision 258): read-only, from timelines and persona files."""

import dataclasses
import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.backends.errors import NotFoundError
from control_center.backends.local_queue_runs import read_decisions
from control_center.backends.mock.local_queue import run_fixture
from control_center.backends.personas import REPO_DIR, FilePersonas
from tests.control_center.conftest import make_config
from tests.control_center.test_local_queue import NOW, export
from tests.control_center.test_local_queue_runs import save

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}
PERSONA = """---
id: {id}
name: Tester
profile: P07
class_max: internal
grants: [fs.read, fs.list]
model_family: REASON
burst: false
---
You test things.
"""


def test_decisions_are_newest_first_without_final_lines(tmp_path: Path) -> None:
    """Every reasoned, non-final step of the latest attempt, newest first, across jobs."""
    save(tmp_path, run_fixture("wi2-work-item-list", 1, NOW), "wi2-work-item-list", 1)
    old = run_fixture("i1-idea-create", 1, NOW)
    old["steps"][0]["reason"] = "old attempt"
    save(tmp_path, old, "i1-idea-create", 1)
    newer = run_fixture("i1-idea-create", 1, NOW)
    newer["attempt"] = 2
    newer["steps"][1]["reason"] = "   "
    save(tmp_path, newer, "i1-idea-create", 2)
    found = read_decisions(tmp_path)
    assert found.jobs_read == 2
    reasons = [d.reason for d in found.decisions]
    assert "old attempt" not in reasons
    assert all(r.strip() for r in reasons)
    assert {d.attempt for d in found.decisions if d.id == "i1-idea-create"} == {2}
    assert len([d for d in found.decisions if d.id == "i1-idea-create"]) == 2
    assert len([d for d in found.decisions if d.id == "wi2-work-item-list"]) == 3
    times = [d.time for d in found.decisions if d.time is not None]
    assert times == sorted(times, reverse=True)


def test_decisions_skip_links_and_odd_names(tmp_path: Path) -> None:
    """A linked job folder, an odd folder name or attempt file is never read."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "1.json").write_text(json.dumps(run_fixture("i1-idea-create", 1, NOW)))
    (tmp_path / "runs").mkdir()
    os.symlink(elsewhere, tmp_path / "runs" / "i1-idea-create")
    (tmp_path / "runs" / "Bad.Name").mkdir()
    (tmp_path / "runs" / "ok-job").mkdir()
    (tmp_path / "runs" / "ok-job" / "0.json").write_text("{}")
    assert read_decisions(tmp_path).decisions == []
    assert read_decisions(tmp_path / "missing").jobs_read == 0


def test_personas_read_the_repo_files() -> None:
    """Every shipped persona file passes the loader and shows sorted grants."""
    overview = FilePersonas(REPO_DIR).overview()
    assert len(overview.personas) >= 50 and overview.unreadable == []
    first = overview.personas[0]
    assert first.grants == sorted(first.grants)
    assert [p.id for p in overview.personas] == sorted(p.id for p in overview.personas)
    detail = FilePersonas(REPO_DIR).get(first.id)
    assert detail.prompt.strip() and detail.id == first.id


def test_bad_and_linked_persona_files_are_listed_not_shown(tmp_path: Path) -> None:
    """A refused file is listed with its reason; a link is refused; get 404s for both."""
    (tmp_path / "good-one.md").write_text(PERSONA.format(id="good-one"))
    (tmp_path / "wrong-name.md").write_text(PERSONA.format(id="other-id"))
    (tmp_path / "wide.md").write_text(PERSONA.format(id="wide").replace("fs.list", "net.fetch"))
    os.symlink(tmp_path / "good-one.md", tmp_path / "linked.md")
    (tmp_path / "README.md").write_text("not a persona")
    personas = FilePersonas(tmp_path)
    overview = personas.overview()
    assert [p.id for p in overview.personas] == ["good-one"]
    assert sorted(u.file for u in overview.unreadable) == ["linked.md", "wide.md", "wrong-name.md"]
    for name in ("wrong-name", "wide", "linked", "README", "../good-one", "missing"):
        with pytest.raises(NotFoundError):
            personas.get(name)
    assert personas.get("good-one").class_max == "internal"


@pytest.fixture
def live(tmp_path: Path) -> Iterator[tuple[TestClient, Path]]:
    """The installed Brain, reading the queue export from tmp_path."""
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        data="live",
        queue_export=tmp_path / "queue.json",
    )
    with TestClient(create_app(config), headers=OWNER) as client:
        yield client, tmp_path


def test_routes_serve_decisions_and_personas(live: tuple[TestClient, Path]) -> None:
    """The installed Brain serves both read-only views to the Owner and 404s an unknown persona."""
    client, folder = live
    (folder / "queue.json").write_text(json.dumps(export()))
    save(folder, run_fixture("i1-idea-create", 1, NOW))
    body = client.get(f"{API}/local-queue/decisions").json()
    assert body["jobs_read"] == 1 and len(body["decisions"]) == 3
    personas = client.get(f"{API}/personas").json()["personas"]
    assert personas and client.get(f"{API}/personas/{personas[0]['id']}").status_code == 200
    assert client.get(f"{API}/personas/no-such-one").status_code == 404
    stranger = {"Tailscale-User-Login": "x@e.com"}
    assert client.get(f"{API}/personas", headers=stranger).status_code == 403


def test_mock_brain_serves_fixture_decisions(client: TestClient) -> None:
    """On mock data the fixture timelines' reasons show."""
    body = client.get(f"{API}/local-queue/decisions").json()
    assert body["jobs_read"] == 2 and len(body["decisions"]) == 6
