"""Reject a short read even if the truncated prefix is valid JSON.

Tests that release_targets rejects a file whose read returns fewer bytes
than the file reports via fstat, and that the real packaged plan is accepted.
"""

import json
import sys
from pathlib import Path
from unittest.mock import patch

# Load build_evidence from scripts/local-coder via sys.path + importlib
_local_coder = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
if str(_local_coder) not in sys.path:
    sys.path.insert(0, str(_local_coder))
import importlib

build_evidence = importlib.import_module("build_evidence")


def _make_plan_with_tasks(tmp_path: Path, task_ids: list[str]) -> Path:
    """Write a minimal valid plan JSON to tmp_path and return the path."""
    plan: dict = {
        "updated": "2026-12-29",
        "focus": {"phase": "2"},
        "roadmap": {
            "version": 1,
            "milestones": [
                {
                    "id": "ms1",
                    "group": "test",
                    "scope": "first",
                    "title": "Test milestone",
                    "state": "done",
                    "detail": "Test detail",
                    "tasks": task_ids,
                }
            ],
        },
    }
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan))
    return plan_path


def test_short_read_rejects_valid_prefix(tmp_path: Path) -> None:
    """A truncated read returns fewer bytes than fstat reports and is rejected."""
    task_ids = ["synth-task-001", "synth-task-002"]
    plan_path = _make_plan_with_tasks(tmp_path, task_ids)
    # Read the full content to get the valid JSON prefix
    full_content = plan_path.read_bytes()

    # Create a version with extra spaces appended so the file is larger
    # but the JSON prefix is still valid
    padded_content = full_content + b"  "
    padded_path = tmp_path / "padded_plan.json"
    padded_path.write_bytes(padded_content)

    # Patch os.read to return only the valid JSON prefix (without padding)
    # This simulates a truncated read where len(raw) != info.st_size
    def patched_read(fd: int, nbytes: int) -> bytes:
        # Assert the bound argument is 256*1024 + 1
        assert nbytes == 256 * 1024 + 1
        # Return only the original valid prefix (shorter than file size)
        return full_content

    with patch("os.read", side_effect=patched_read):
        result = build_evidence.release_targets(padded_path)
        # Size mismatch: read returned fewer bytes than fstat reported
        assert result == frozenset()

    # Restore: actual read should accept it (padded content is valid JSON
    # since trailing whitespace is ignored by json.loads)
    result = build_evidence.release_targets(padded_path)
    expected = frozenset(task_ids)
    assert result == expected


def _collect_tasks_from_milestones(milestones: list) -> set[str]:
    """Collect all task strings from milestone entries."""
    tasks: set[str] = set()
    for milestone in milestones:
        task_list = milestone.get("tasks", [])
        if not isinstance(task_list, list):
            continue
        for t in task_list:
            if isinstance(t, str):
                tasks.add(t)
    return tasks


def test_release_targets_default_matches_independent_tasks() -> None:
    """The default release_targets matches tasks from roadmap.milestones loaded via pathlib."""
    # Load the packaged plan's tasks via release_targets
    packaged_targets = build_evidence.release_targets()

    # Independent reference: load roadmap.milestones[].tasks from the repo
    plan_path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "control_center"
        / "data"
        / "build_progress.json"
    )
    data = json.loads(plan_path.read_text())
    roadmap = data.get("roadmap", {})
    milestones = roadmap.get("milestones", [])
    independent_frozenset = frozenset(_collect_tasks_from_milestones(milestones))

    # The results should match and be nonempty
    assert packaged_targets == independent_frozenset
    assert len(packaged_targets) > 0
