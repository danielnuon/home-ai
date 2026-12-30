"""Verify that the offline preview never receives target ids from build_progress."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from control_center.routes.build_progress import load_build_progress

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def build_progress_payload(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Run the export once and return build_progress fixtures."""
    dest = tmp_path_factory.mktemp("mock_world") / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    return payload["fixtures"]["build_progress"]


def test_build_progress_fixture_matches_model_dump(
    build_progress_payload: dict,
) -> None:
    """The exported build_progress fixture equals the model dump from load_build_progress."""
    expected = load_build_progress().model_dump(mode="json")
    assert build_progress_payload == expected


def test_roadmap_reported_is_null(build_progress_payload: dict) -> None:
    """The roadmap reported field is null in the exported world."""
    roadmap = build_progress_payload["roadmap"]
    assert roadmap["reported"] is None


def test_roadmap_milestones_is_nonempty(build_progress_payload: dict) -> None:
    """The roadmap milestones list is nonempty."""
    roadmap = build_progress_payload["roadmap"]
    milestones = roadmap["milestones"]
    assert isinstance(milestones, list)
    assert len(milestones) > 0


def test_milestones_no_tasks_key(build_progress_payload: dict) -> None:
    """No milestone exposes a tasks key."""
    roadmap = build_progress_payload["roadmap"]
    milestones = roadmap["milestones"]
    for milestone in milestones:
        assert "tasks" not in milestone


def test_milestones_no_finish_key(build_progress_payload: dict) -> None:
    """No milestone exposes a finish key."""
    roadmap = build_progress_payload["roadmap"]
    milestones = roadmap["milestones"]
    for milestone in milestones:
        assert "finish" not in milestone


def test_milestones_no_nonempty_activity(build_progress_payload: dict) -> None:
    """No milestone has any nonempty activity field."""
    roadmap = build_progress_payload["roadmap"]
    milestones = roadmap["milestones"]
    for milestone in milestones:
        assert milestone["activity"] == ""
        assert milestone["title"] != ""
        assert "tasks" not in milestone
        assert "finish" not in milestone
        assert "reported" not in milestone
