"""Tests for milestone_status: activity and completion from exact named states."""

from control_center.backends.build_milestones import milestone_status


def _tasks(ids: list[str]) -> list[str]:
    """Return the task ids list."""
    return ids


def _states(mapping: dict[str, str]) -> dict[str, str]:
    """Return the states mapping."""
    return mapping


# --- Basic transitions ---


def test_all_done_with_finish_done() -> None:
    """All tasks done and finish is 'done' yields state 'done'."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "done", "t2": "done"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "done"
    assert activity == "2 of 2 tasks done"


def test_all_done_with_finish_verify() -> None:
    """All tasks done but finish is 'verify' yields state 'verify'."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "done", "t2": "done"})
    state, activity = milestone_status(tasks, states, "building", "verify")
    assert state == "verify"
    assert activity == "2 of 2 tasks done"


def test_mixed_states_becomes_building() -> None:
    """Some done with some running: state becomes 'building'."""
    tasks = _tasks(["t1", "t2", "t3"])
    states = _states({"t1": "done", "t2": "running", "t3": "pending"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == "1 of 3 tasks done · 1 in running · 1 in pending"


def test_only_pending_and_blocked() -> None:
    """Only pending and blocked: keep current state."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "pending", "t2": "blocked"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 1 in pending · 1 in blocked"


def test_unplanned_current_becomes_waiting() -> None:
    """Unplanned current with only pending/blocked becomes 'waiting'."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "pending", "t2": "blocked"})
    state, activity = milestone_status(tasks, states, "unplanned", "done")
    assert state == "waiting"
    assert activity == "0 of 2 tasks done · 1 in pending · 1 in blocked"


def test_only_review_not_done() -> None:
    """Tasks in review with others remaining yields 'building'."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "review", "t2": "pending"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 1 in review · 1 in pending"


# --- Edge cases: empty, duplicate, missing ---


def test_no_tasks() -> None:
    """Empty task list: keep current with empty activity."""
    tasks: list[str] = []
    states: dict[str, str] = {}
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""


def test_duplicate_task_ids() -> None:
    """Duplicate task ids: reject, keep current."""
    tasks = _tasks(["t1", "t1"])
    states = _states({"t1": "done"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""


def test_missing_task_id() -> None:
    """Task id not in states: reject, keep current."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "done"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""


# --- Edge cases: invalid states ---


def test_current_done_keeps_current() -> None:
    """Current is 'done': keep current with empty activity."""
    tasks = _tasks(["t1"])
    states = _states({"t1": "done"})
    state, activity = milestone_status(tasks, states, "done", "done")
    assert state == "done"
    assert activity == ""


def test_unknown_finish_state() -> None:
    """Unknown finish state: reject, keep current."""
    tasks = _tasks(["t1"])
    states = _states({"t1": "done"})
    state, activity = milestone_status(tasks, states, "building", "garbage")
    assert state == "building"
    assert activity == ""


def test_nearly_matching_finish() -> None:
    """Near-match finish like 'done_' or 'verify_' is rejected."""
    tasks = _tasks(["t1"])
    states = _states({"t1": "done"})
    state, activity = milestone_status(tasks, states, "building", "done_")
    assert state == "building"
    assert activity == ""
    state, activity = milestone_status(tasks, states, "building", "verify_")
    assert state == "building"
    assert activity == ""


# --- Edge cases: cancelled and hidden states ---


def test_cancelled_state_rejected() -> None:
    """Task in 'cancelled' state: reject, keep current."""
    tasks = _tasks(["t1"])
    states = _states({"t1": "cancelled"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""


def test_superseded_state_rejected() -> None:
    """Task in 'superseded' state: reject, keep current."""
    tasks = _tasks(["t1"])
    states = _states({"t1": "superseded"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""


# --- Positive tracking of all five buckets ---


def test_all_five_buckets_positive() -> None:
    """All five tracked states present with positive counts."""
    tasks = _tasks(["t1", "t2", "t3", "t4", "t5"])
    states = _states(
        {
            "t1": "done",
            "t2": "review",
            "t3": "running",
            "t4": "pending",
            "t5": "blocked",
        }
    )
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert (
        activity == "1 of 5 tasks done · 1 in review · 1 in running · 1 in pending · 1 in blocked"
    )


# --- Unrelated invalid keys ---


def test_unrelated_invalid_keys_in_states() -> None:
    """Unrelated keys in states mapping are ignored."""
    tasks = _tasks(["t1"])
    states: dict[str, str] = {"t1": "done", "unrelated_key": "something", "another": "thing"}
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "done"
    assert activity == "1 of 1 tasks done"


def test_unrelated_keys_with_invalid_value_for_tracked_task() -> None:
    """If a tracked task has an invalid state, it is rejected."""
    tasks = _tasks(["t1", "t2"])
    states: dict[str, str] = {"t1": "done", "t2": "cancelled"}
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""


# --- Unchanged input ---


def test_unchanged_input() -> None:
    """The function does not mutate its inputs."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "done", "t2": "done"})
    tasks_copy = list(tasks)
    states_copy = dict(states)
    milestone_status(tasks, states, "building", "done")
    assert tasks == tasks_copy
    assert states == states_copy


# --- Optional zero fields ---


def test_zero_counts_for_some_buckets() -> None:
    """Some buckets have zero counts; activity omits them."""
    tasks = _tasks(["t1", "t2", "t3"])
    states = _states({"t1": "done", "t2": "done", "t3": "pending"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == "2 of 3 tasks done · 1 in pending"


def test_all_pending_zero_others() -> None:
    """Only pending tasks, zero in all others."""
    tasks = _tasks(["t1", "t2"])
    states = _states({"t1": "pending", "t2": "pending"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 2 in pending"


# --- Near matches for state names ---


def test_near_match_state_names_rejected() -> None:
    """State names like 'running_' or 'don' are rejected."""
    tasks = _tasks(["t1"])
    states = _states({"t1": "running_"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""
    states = _states({"t1": "don"})
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "building"
    assert activity == ""
