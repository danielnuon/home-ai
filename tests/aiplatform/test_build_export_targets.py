"""Tests for build_evidence.visible_states: public code tasks filtered by targets.

The visible_states function returns a dict mapping task id to state for
public code tasks whose id is in the targets set and whose state is one of
the allowed states, excluding hidden ids.
"""

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))


def _make_task(task_id: str, state: str, **extra: str) -> dict:
    """Build a minimal task dict with the given id and state."""
    task: dict = {"id": task_id, "state": state, "job": "code", "data_class": "public"}
    task.update(extra)
    return task


def _build_tasks(states: list[str], prefix: str = "t") -> list[dict]:
    """Return a list of public code tasks, one per state."""
    return [_make_task(f"{prefix}-{i}", s) for i, s in enumerate(states)]


def _import_build_evidence():
    """Import build_evidence inside a test function."""
    import importlib

    return importlib.import_module("build_evidence")


def _all_allowed_states() -> list[str]:
    """Return the allowed states in order."""
    return ["done", "running", "pending", "blocked", "review"]


def test_visible_states_returns_dict_of_id_to_state(tmp_path: Path) -> None:
    """visible_states returns a mapping from id to state for requested tasks."""
    be = _import_build_evidence()
    tasks = _build_tasks(_all_allowed_states())
    targets = frozenset(t["id"] for t in tasks)
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert isinstance(result, dict)
    for tid, st in result.items():
        assert isinstance(tid, str)
        assert isinstance(st, str)


def test_visible_states_filters_by_targets(tmp_path: Path) -> None:
    """Only tasks whose id is in targets appear in the result."""
    be = _import_build_evidence()
    tasks = _build_tasks(_all_allowed_states())
    targets = frozenset([tasks[0]["id"]])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert result == {tasks[0]["id"]: tasks[0]["state"]}


def test_visible_states_duplicate_ids(tmp_path: Path) -> None:
    """Duplicate ids with different states: only the unique tracked id gets a result."""
    be = _import_build_evidence()
    # Two rows with the same id but different states, plus a third unique tracked id
    tasks = [
        _make_task("dup-id", "done"),
        _make_task("dup-id", "running"),
        _make_task("unique-id", "pending"),
    ]
    targets = frozenset(["dup-id", "unique-id"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    # Only the unique id gets a result; the duplicate id does not
    assert result == {"unique-id": "pending"}


def test_visible_states_excludes_hidden_ids(tmp_path: Path) -> None:
    """A task whose id is in hidden is absent from the result."""
    be = _import_build_evidence()
    tasks = _build_tasks(_all_allowed_states())
    targets = frozenset(t["id"] for t in tasks)
    hidden = {tasks[0]["id"]}
    result = be.visible_states(tasks, targets, hidden)
    assert tasks[0]["id"] not in result


def test_visible_states_excludes_untracked_jobs(tmp_path: Path) -> None:
    """A task whose id is not in targets is absent."""
    be = _import_build_evidence()
    tasks = _build_tasks(_all_allowed_states())
    targets = frozenset()
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert result == {}


def test_visible_states_excludes_private_was_private(tmp_path: Path) -> None:
    """A task with was_private=True is excluded."""
    be = _import_build_evidence()
    task = _make_task("t-private", "done", was_private=True)
    tasks = [task]
    targets = frozenset(["t-private"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-private" not in result


def test_visible_states_excludes_restricted_data_class(tmp_path: Path) -> None:
    """A task with data_class='restricted' is excluded."""
    be = _import_build_evidence()
    task = _make_task("t-restricted", "done", data_class="restricted")
    tasks = [task]
    targets = frozenset(["t-restricted"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-restricted" not in result


def test_visible_states_excludes_internal_data_class(tmp_path: Path) -> None:
    """A task with data_class='internal' is excluded."""
    be = _import_build_evidence()
    task = _make_task("t-internal", "done", data_class="internal")
    tasks = [task]
    targets = frozenset(["t-internal"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-internal" not in result


def test_visible_states_excludes_work_step_tasks(tmp_path: Path) -> None:
    """A task with work_step=True is excluded."""
    be = _import_build_evidence()
    task = _make_task("t-workstep", "done", work_step=True)
    tasks = [task]
    targets = frozenset(["t-workstep"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-workstep" not in result


def test_visible_states_excludes_review_jobs(tmp_path: Path) -> None:
    """A task with job='review' is excluded."""
    be = _import_build_evidence()
    task = _make_task("t-review", "done", job="review")
    tasks = [task]
    targets = frozenset(["t-review"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-review" not in result


def test_visible_states_excludes_superseded_state(tmp_path: Path) -> None:
    """A task with state='superseded' is excluded (not an allowed state)."""
    be = _import_build_evidence()
    task = _make_task("t-super", "superseded")
    tasks = [task]
    targets = frozenset(["t-super"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-super" not in result


def test_visible_states_excludes_cancelled_state(tmp_path: Path) -> None:
    """A task with state='cancelled' is excluded (not an allowed state)."""
    be = _import_build_evidence()
    task = _make_task("t-cancel", "cancelled")
    tasks = [task]
    targets = frozenset(["t-cancel"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-cancel" not in result


def test_visible_states_excludes_unknown_state(tmp_path: Path) -> None:
    """A task with an unknown state is excluded."""
    be = _import_build_evidence()
    task = _make_task("t-unknown", "foobar")
    tasks = [task]
    targets = frozenset(["t-unknown"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-unknown" not in result


def test_visible_states_excludes_missing_data_class(tmp_path: Path) -> None:
    """A task missing data_class is excluded."""
    be = _import_build_evidence()
    task = {"id": "t-nodata", "state": "done", "job": "code"}
    tasks = [task]
    targets = frozenset(["t-nodata"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-nodata" not in result


def test_visible_states_excludes_non_code_jobs(tmp_path: Path) -> None:
    """A task with job='draft' is excluded (not public code)."""
    be = _import_build_evidence()
    task = _make_task("t-draft", "done", job="draft")
    tasks = [task]
    targets = frozenset(["t-draft"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-draft" not in result


def test_visible_states_no_raw_title_note_branch(tmp_path: Path) -> None:
    """The result values are state strings only, no raw title/note/branch."""
    be = _import_build_evidence()
    task = _make_task("t-clean", "done", title="my title", note="my note", branch="main")
    tasks = [task]
    targets = frozenset(["t-clean"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert result == {"t-clean": "done"}
    for val in result.values():
        assert val == "done"


def test_visible_states_exercises_all_allowed_states(tmp_path: Path) -> None:
    """Every allowed state appears in the result when the task is requested."""
    be = _import_build_evidence()
    tasks = _build_tasks(_all_allowed_states())
    targets = frozenset(t["id"] for t in tasks)
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    for task in tasks:
        assert task["id"] in result
        assert result[task["id"]] == task["state"]


def test_visible_states_preserves_inputs(tmp_path: Path) -> None:
    """visible_states does not mutate tasks, targets or hidden."""
    be = _import_build_evidence()
    tasks = _build_tasks(_all_allowed_states())
    targets = frozenset(t["id"] for t in tasks)
    hidden = {"t-0"}
    tasks_copy = [dict(t) for t in tasks]
    targets_copy = frozenset(targets)
    hidden_copy = set(hidden)
    be.visible_states(tasks, targets, hidden)
    assert tasks == tasks_copy
    assert targets == targets_copy
    assert hidden == hidden_copy


def test_visible_states_no_600_row_cap(tmp_path: Path) -> None:
    """900 unrelated rows plus a requested done row at index 901 proves no cap."""
    be = _import_build_evidence()
    # 900 unrelated tasks with non-requested ids
    unrelated = [_make_task(f"unrelated-{i}", "done") for i in range(900)]
    # A requested done row at index 901
    requested = _make_task("t-target", "done")
    tasks = [*unrelated, requested]
    targets = frozenset(["t-target"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-target" in result
    assert result["t-target"] == "done"


def test_visible_states_similar_prefix_not_tracked(tmp_path: Path) -> None:
    """A task with a similar-prefix id that is not in targets is absent."""
    be = _import_build_evidence()
    task = _make_task("t-target-extra", "done")
    tasks = [task]
    targets = frozenset(["t-target"])
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert "t-target-extra" not in result


def test_visible_states_mixed_allowed_and_disallowed(tmp_path: Path) -> None:
    """Only allowed public code tasks in targets survive the filter."""
    be = _import_build_evidence()
    tasks = [
        _make_task("t-done", "done"),
        _make_task("t-running", "running"),
        _make_task("t-pending", "pending"),
        _make_task("t-blocked", "blocked"),
        _make_task("t-review", "review"),
        _make_task("t-super", "superseded"),
        _make_task("t-cancel", "cancelled"),
        _make_task("t-unknown", "foobar"),
        _make_task("t-restricted", "done", data_class="restricted"),
        _make_task("t-internal", "done", data_class="internal"),
        _make_task("t-workstep", "done", work_step=True),
        _make_task("t-draft", "done", job="draft"),
    ]
    allowed_ids = {"t-done", "t-running", "t-pending", "t-blocked", "t-review"}
    targets = frozenset(allowed_ids)
    hidden: set[str] = set()
    result = be.visible_states(tasks, targets, hidden)
    assert set(result) == allowed_ids
    for tid in allowed_ids:
        assert result[tid] == next(t["state"] for t in tasks if t["id"] == tid)
