"""Tests for the build progress roadmap's milestone structure and consistency."""

import json
import re

from control_center.routes.build_progress import load_build_progress

ALLOWED_STATES = {"done", "building", "waiting", "optional"}
ALLOWED_SCOPES = {"first", "full", "later"}
FINISH_CHOICES = {"done", "verify"}
TASK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def test_roadmap_is_none_in_current_file() -> None:
    """The existing plan has no roadmap yet; the field is None."""
    progress = load_build_progress()
    assert progress.roadmap is None


def test_serialized_plan_has_no_tasks_or_finish_keys() -> None:
    """The serialized model dump of the plan contains no tasks or finish keys."""
    progress = load_build_progress()
    dump = json.loads(progress.model_dump_json())
    for phase in dump.get("phases", []):
        assert "tasks" not in phase, "phase should not have tasks"
        assert "finish" not in phase, "phase should not have finish"


def test_roadmap_has_all_scopes() -> None:
    """The roadmap has all of first, full, later scopes."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    scopes = {m.scope for m in roadmap.milestones}
    assert scopes == ALLOWED_SCOPES


def test_milestones_have_unique_stable_hyphen_ids() -> None:
    """Milestones each have unique stable lowercase hyphen ids."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    ids = [m.id for m in roadmap.milestones]
    assert len(ids) == len(set(ids)), "milestone ids must be unique"
    for mid in ids:
        assert mid == mid.lower(), f"id {mid} must be lowercase"
        assert "-" in mid, f"id {mid} must contain hyphens"


def test_milestones_have_nonblank_details() -> None:
    """Each milestone has nonblank group, title, detail, and evidence."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    for m in roadmap.milestones:
        assert m.group.strip(), "group must be nonblank"
        assert m.title.strip(), "title must be nonblank"
        assert m.detail.strip(), "detail must be nonblank"
        assert m.evidence.strip(), "evidence must be nonblank"


def test_milestones_have_valid_state_and_scope() -> None:
    """Milestone state and scope are in the allowed sets."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    for m in roadmap.milestones:
        assert m.state in ALLOWED_STATES, f"state {m.state} not allowed"
        assert m.scope in ALLOWED_SCOPES, f"scope {m.scope} not allowed"


def test_milestones_have_no_activity() -> None:
    """Milestones have no activity field set."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    for m in roadmap.milestones:
        assert m.activity is None, "milestone activity must be None"


def test_milestones_have_valid_finish_choice() -> None:
    """Each milestone's finish choice is done or verify."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    for m in roadmap.milestones:
        assert m.finish in FINISH_CHOICES, f"finish {m.finish} not allowed"


def test_tasks_are_unique_and_flattened() -> None:
    """Flattened .tasks lists are unique, nonempty collectively, and IDs match the regex."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    all_tasks: list[str] = []
    for m in roadmap.milestones:
        all_tasks.extend(m.tasks)
    assert all_tasks, "tasks must be nonempty collectively"
    assert len(all_tasks) == len(set(all_tasks)), "task ids must be unique"
    for tid in all_tasks:
        assert TASK_ID_RE.fullmatch(tid), f"task id {tid} does not match regex"


def test_roadmap_reported_is_none() -> None:
    """The roadmap's reported field is None in the file."""
    progress = load_build_progress()
    roadmap = progress.roadmap
    assert roadmap is not None
    assert roadmap.reported is None
