"""Job timelines (decision 257): Brain reads each attempt's scrubbed export safely, read-only."""

import dataclasses
import importlib.util
import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.backends.local_queue import parse_export
from control_center.backends.local_queue_runs import FileJobs, parse_run, read_run, run_path
from control_center.backends.mock.local_queue import run_fixture
from tests.control_center.conftest import make_config
from tests.control_center.test_local_queue import NOW, export

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}
_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_DIR))
_SPEC = importlib.util.spec_from_file_location("run_export_brain", _DIR / "run_export.py")
assert _SPEC is not None and _SPEC.loader is not None
rx = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rx)

# A made-up key in the shape the scrubber looks for, never a real one.
PLANTED = "AKIA" + "Z" * 16


def save(folder: Path, data: Any, task_id: str = "i1-idea-create", attempt: int = 1) -> None:
    """Write `data` where the queue writes an attempt's export."""
    (folder / "runs" / task_id).mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data)
    (folder / "runs" / task_id / f"{attempt}.json").write_text(text)


def test_fixture_reads_back() -> None:
    """The mock run parses with its steps, last commands and route."""
    run = parse_run(run_fixture("wi2-work-item-list", 1, NOW), "wi2-work-item-list", 1)
    assert run is not None and not run.running and run.route == "local"
    assert run.steps[-1].final and run.steps[-1].files[0].added == 18
    assert run.steps[1].commands[0].exit == 1


def test_queue_export_round_trips_scrubbed(tmp_path: Path) -> None:
    """What the queue writes, Brain reads; a planted secret never reaches the page."""
    trail = tmp_path / "timeline.jsonl"
    lines = [
        {
            "start": True,
            "time": "2026-12-18T10:00:00+00:00",
            "route": "local",
            "model": "m",
            "step_limit": 60,
        },
        {
            "step": 1,
            "time": "2026-12-18T10:00:05+00:00",
            "reason": f"use {PLANTED}",
            "commands": [{"command": "env", "exit": 0, "excerpt": f"KEY={PLANTED}"}],
            "approvals": [],
        },
    ]
    trail.write_text("".join(json.dumps(line) + "\n" for line in lines))
    task = {"id": "wd1-item-page", "data_class": "internal"}
    assert rx.export_run(tmp_path, task, 2, trail, running=True)
    run = read_run(tmp_path, "wd1-item-page", 2)
    assert run is not None and run.running and run.step_limit == 60
    body = run.model_dump_json()
    assert PLANTED not in body
    assert "[redacted" in run.steps[0].commands[0].excerpt  # type: ignore[operator]


@pytest.mark.parametrize(
    ("task_id", "attempt"), [("../x", 1), ("A", 1), ("ok", 0), ("ok", 100), ("", 1)]
)
def test_odd_ids_and_attempts_build_no_path(task_id: str, attempt: int) -> None:
    """Only a plain slug and an attempt in 1..99 make a path."""
    assert run_path(Path("/x"), task_id, attempt) is None


@pytest.mark.parametrize(
    "data",
    [
        "not json",
        "[" * 100_000,
        json.dumps({"version": 2, "id": "i1-idea-create", "attempt": 1}),
        json.dumps({"version": 1, "id": "other", "attempt": 1}),
        json.dumps({"version": 1, "id": "i1-idea-create", "attempt": 2}),
    ],
)
def test_bad_or_mismatched_exports_read_as_none(tmp_path: Path, data: str) -> None:
    """Junk, a newer version or another run's file is never shown."""
    save(tmp_path, data)
    assert read_run(tmp_path, "i1-idea-create", 1) is None


def test_linked_run_file_is_refused(tmp_path: Path) -> None:
    """A symlink in place of the export is not followed."""
    target = tmp_path / "elsewhere.json"
    target.write_text(json.dumps(run_fixture("i1-idea-create", 1, NOW)))
    (tmp_path / "runs" / "i1-idea-create").mkdir(parents=True)
    os.symlink(target, tmp_path / "runs" / "i1-idea-create" / "1.json")
    assert read_run(tmp_path, "i1-idea-create", 1) is None


def test_fields_are_capped_and_junk_steps_dropped(tmp_path: Path) -> None:
    """Text over its cap is cut, a step without a number is dropped, an odd route is local."""
    data = run_fixture("i1-idea-create", 1, NOW)
    data["route"] = "elsewhere"
    data["steps"][0]["reason"] = "r" * 5000
    data["steps"].append({"reason": "no number"})
    data["steps"].append("junk")
    save(tmp_path, data)
    run = read_run(tmp_path, "i1-idea-create", 1)
    assert run is not None and run.route == "local"
    assert len(run.steps[0].reason) <= 1000
    assert len(run.steps) == 3


def test_fingerprint_changes_when_a_run_does(tmp_path: Path) -> None:
    """An open timeline refreshes: the fingerprint moves when an attempt's export is written."""
    jobs = FileJobs(tmp_path / "queue.json")
    before = jobs.fingerprint()
    save(tmp_path, run_fixture("i1-idea-create", 1, NOW))
    assert jobs.fingerprint() != before


@pytest.fixture
def live(tmp_path: Path) -> Iterator[tuple[TestClient, Path]]:
    """The installed Brain, reading the export from tmp_path."""
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        data="live",
        queue_export=tmp_path / "queue.json",
    )
    with TestClient(create_app(config), headers=OWNER) as client:
        yield client, tmp_path


def test_route_serves_a_run_and_404s_without_one(live: tuple[TestClient, Path]) -> None:
    """GET /local-queue/runs/<id>/<attempt> returns the run, or 404 when none was exported."""
    client, folder = live
    (folder / "queue.json").write_text(json.dumps(export()))
    url = f"{API}/local-queue/runs/i1-idea-create/1"
    assert client.get(url).status_code == 404
    save(folder, run_fixture("i1-idea-create", 1, NOW))
    body = client.get(url).json()
    assert body["running"] is True and len(body["steps"]) == 3
    assert client.get(f"{API}/local-queue/runs/i1-idea-create/2").status_code == 404
    assert client.get(f"{API}/local-queue/runs/..%2Fx/1").status_code == 404


def test_someone_else_is_refused(live: tuple[TestClient, Path]) -> None:
    """Only the Owner's login gets a timeline."""
    client, _ = live
    answer = client.get(
        f"{API}/local-queue/runs/i1-idea-create/1", headers={"Tailscale-User-Login": "x@e.com"}
    )
    assert answer.status_code == 403


def test_mock_brain_serves_the_fixture_runs(client: TestClient) -> None:
    """On mock data the running task and one finished task have timelines."""
    assert client.get(f"{API}/local-queue/runs/i1-idea-create/1").json()["running"] is True
    done = client.get(f"{API}/local-queue/runs/wi2-work-item-list/1").json()
    assert done["steps"][-1]["final"] is True


def test_task_class_reaches_the_page() -> None:
    """The page knows a task's class (restricted timelines are not in the export)."""
    data = export()
    data["tasks"][0]["data_class"] = "restricted"
    data["tasks"][1]["data_class"] = "weird"
    view = parse_export(data, NOW)
    assert view.tasks[0].data_class == "restricted"
    assert view.tasks[1].data_class == "unknown"
    assert view.tasks[2].data_class == "public"
