"""Verify that the offline preview never receives target ids from build_progress."""

import json
import subprocess
import sys
from pathlib import Path

from control_center.routes.build_progress import load_build_progress

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_build_progress_fixture_matches_model_dump(tmp_path: Path) -> None:
    """The exported build_progress fixture equals the model dump from load_build_progress."""
    dest = tmp_path / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    fixtures = payload["fixtures"]
    assert "build_progress" in fixtures
    expected = load_build_progress().model_dump(mode="json")
    assert fixtures["build_progress"] == expected


def test_roadmap_reported_is_null(tmp_path: Path) -> None:
    """The roadmap reported field is null in the exported world."""
    dest = tmp_path / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    fixtures = payload["fixtures"]
    assert "roadmap" in fixtures
    assert fixtures["roadmap"]["reported"] is None


def test_roadmap_milestones_is_nonempty(tmp_path: Path) -> None:
    """The roadmap milestones list is nonempty."""
    dest = tmp_path / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    fixtures = payload["fixtures"]
    assert "roadmap" in fixtures
    milestones = fixtures["roadmap"]["milestones"]
    assert isinstance(milestones, list)
    assert len(milestones) > 0


def test_milestones_no_tasks_key(tmp_path: Path) -> None:
    """No milestone exposes a tasks key."""
    dest = tmp_path / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    fixtures = payload["fixtures"]
    milestones = fixtures["roadmap"]["milestones"]
    for milestone in milestones:
        assert "tasks" not in milestone


def test_milestones_no_finish_key(tmp_path: Path) -> None:
    """No milestone exposes a finish key."""
    dest = tmp_path / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    fixtures = payload["fixtures"]
    milestones = fixtures["roadmap"]["milestones"]
    for milestone in milestones:
        assert "finish" not in milestone


def test_milestones_no_nonempty_activity(tmp_path: Path) -> None:
    """No milestone has any nonempty activity field."""
    dest = tmp_path / "mock_world.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "export_mock_world.py"), str(dest)],
        check=True,
    )
    payload = json.loads(dest.read_text(encoding="utf-8"))
    fixtures = payload["fixtures"]
    milestones = fixtures["roadmap"]["milestones"]
    for milestone in milestones:
        for _key, value in milestone.items():
            if isinstance(value, str):
                assert value == ""
            elif isinstance(value, list):
                assert len(value) == 0
