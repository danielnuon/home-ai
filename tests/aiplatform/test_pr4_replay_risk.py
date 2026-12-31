"""Tests that replay items get risk R2 and are excluded from review."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import local_review
import work_items

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan


@pytest.fixture
def replay_folder(tmp_path: Path) -> Path:
    """A queue folder with a replay item set up."""
    folder = tmp_path / "work" / "replay-1"
    folder.mkdir(parents=True)
    work_items.store_answer(folder, "requirements", REQUIREMENTS)
    slices = plan(CODE)
    work_items.store_answer(folder, "plan", {"version": 1, "slices": slices})
    return folder


@pytest.fixture
def idea_folder(tmp_path: Path) -> Path:
    """A queue folder with an ordinary item set up."""
    folder = tmp_path / "work" / "idea-1"
    folder.mkdir(parents=True)
    work_items.store_answer(folder, "requirements", REQUIREMENTS)
    slices = plan(CODE)
    work_items.store_answer(folder, "plan", {"version": 1, "slices": slices})
    return folder


def test_replay_queue_slices_has_r2(replay_folder: Path) -> None:
    r"""Replay-1 gives 4 specs, each with r'\nrisk: R2\n'."""
    specs = work_items.next_specs(replay_folder, "queue_slices", {})
    assert len(specs) == 4
    for _task_id, spec in specs:
        assert "\nrisk: R2\n" in spec


def test_idea_queue_slices_has_r1(idea_folder: Path) -> None:
    r"""idea-1 gives 4 specs, each with r'\nrisk: R1\n'."""
    specs = work_items.next_specs(idea_folder, "queue_slices", {})
    assert len(specs) == 4
    for _task_id, spec in specs:
        assert "\nrisk: R1\n" in spec


def test_replay_by_id_filters_one(replay_folder: Path) -> None:
    """With the first id already in by_id, replay-1 gives the other 3."""
    by_id: dict[str, Any] = {"replay-1-1i": {}}
    specs = work_items.next_specs(replay_folder, "queue_slices", by_id)
    assert len(specs) == 3


def test_replay_task_not_in_candidates() -> None:
    """A finished task with work_item replay-1 is not listed by candidates."""
    task = {
        "id": "a-1",
        "state": "review",
        "job": "code",
        "data_class": "public",
        "branch": "local/a-1",
        "sha": "c" * 40,
        "updated": "2026-12-31",
        "work_item": "replay-1",
    }
    result = local_review.candidates([task], {})
    assert result == []


def test_idea_task_in_candidates() -> None:
    """A finished task with work_item idea-1 is listed by candidates."""
    task = {
        "id": "a-1",
        "state": "review",
        "job": "code",
        "data_class": "public",
        "branch": "local/a-1",
        "sha": "c" * 40,
        "updated": "2026-12-31",
        "work_item": "idea-1",
    }
    result = local_review.candidates([task], {})
    assert len(result) == 1
    assert result[0] == "a-1"


def test_replay_task_excluded_with_frontier() -> None:
    """The same replay task with its id in the frontier dict is not listed."""
    task = {
        "id": "a-1",
        "state": "review",
        "job": "code",
        "data_class": "public",
        "branch": "local/a-1",
        "sha": "c" * 40,
        "updated": "2026-12-31",
        "work_item": "replay-1",
    }
    frontier: dict[str, Any] = {"a-1": {}}
    result = local_review.candidates([task], frontier)
    assert result == []


def test_only_ordinary_when_both_tasks() -> None:
    """Given both tasks (ids a-1 and b-1), only the ordinary one is listed."""
    idea_task = {
        "id": "a-1",
        "state": "review",
        "job": "code",
        "data_class": "public",
        "branch": "local/a-1",
        "sha": "c" * 40,
        "updated": "2026-12-31",
        "work_item": "idea-1",
    }
    replay_task = {
        "id": "b-1",
        "state": "review",
        "job": "code",
        "data_class": "public",
        "branch": "local/b-1",
        "sha": "d" * 40,
        "updated": "2026-12-31",
        "work_item": "replay-1",
    }
    result = local_review.candidates([idea_task, replay_task], {})
    assert len(result) == 1
    assert result[0] == "a-1"
