"""Tests for lone signals in two-task milestones and input validation."""

from control_center.backends.build_milestones import _validate_inputs, milestone_status

# --- Lone signal tests: one task running/review/done, one pending ---


def test_lone_running_signal() -> None:
    """A single running task with one pending yields building with activity text."""
    tasks = ["one", "two"]
    states = {"one": "running", "two": "pending"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 1 running · 1 pending"


def test_lone_review_signal() -> None:
    """A single review task with one pending yields building with 'in review' text."""
    tasks = ["one", "two"]
    states = {"one": "review", "two": "pending"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 1 in review · 1 pending"


def test_lone_done_signal() -> None:
    """A single done task with one pending yields building with partial done text."""
    tasks = ["one", "two"]
    states = {"one": "done", "two": "pending"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "building"
    assert activity == "1 of 2 tasks done · 1 pending"


def test_lone_running_reversed() -> None:
    """The lone running task can be 'two' instead of 'one'."""
    tasks = ["one", "two"]
    states = {"one": "pending", "two": "running"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 1 running · 1 pending"


def test_lone_review_reversed() -> None:
    """The lone review task can be 'two' instead of 'one'."""
    tasks = ["one", "two"]
    states = {"one": "pending", "two": "review"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "building"
    assert activity == "0 of 2 tasks done · 1 in review · 1 pending"


def test_lone_done_reversed() -> None:
    """The lone done task can be 'two' instead of 'one'."""
    tasks = ["one", "two"]
    states = {"one": "pending", "two": "done"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "building"
    assert activity == "1 of 2 tasks done · 1 pending"


# --- Both pending stays waiting ---


def test_both_pending_stays_waiting() -> None:
    """Both tasks pending keeps the milestone in waiting."""
    tasks = ["one", "two"]
    states = {"one": "pending", "two": "pending"}
    state, activity = milestone_status(tasks, states, "waiting", "verify")
    assert state == "waiting"
    assert activity == "0 of 2 tasks done · 2 pending"


# --- Both done produces verify ---


def test_both_done_produces_verify() -> None:
    """Both tasks done with finish verify yields verify state."""
    tasks = ["one", "two"]
    states = {"one": "done", "two": "done"}
    state, activity = milestone_status(tasks, states, "building", "verify")
    assert state == "verify"
    assert activity == "2 of 2 tasks done"


def test_both_done_finish_done() -> None:
    """Both tasks done with finish done yields done state."""
    tasks = ["one", "two"]
    states = {"one": "done", "two": "done"}
    state, activity = milestone_status(tasks, states, "building", "done")
    assert state == "done"
    assert activity == "2 of 2 tasks done"


# --- Immunity to side effects ---


def test_inputs_not_mutated() -> None:
    """milestone_status does not mutate its input references."""
    tasks = ["one", "two"]
    states = {"one": "running", "two": "pending"}
    tasks_before = list(tasks)
    states_before = dict(states)
    milestone_status(tasks, states, "waiting", "verify")
    assert tasks == tasks_before
    assert states == states_before


def test_inputs_not_mutated_on_validation_failure() -> None:
    """Even on validation failure the inputs remain unchanged."""
    tasks = ["one", "one"]
    states = {"one": "done"}
    tasks_before = list(tasks)
    states_before = dict(states)
    milestone_status(tasks, states, "waiting", "verify")
    assert tasks == tasks_before
    assert states == states_before


# --- Direct _validate_inputs tests ---


def test_validate_inputs_duplicate_ids_returns_false() -> None:
    """Duplicate task ids cause _validate_inputs to return False."""
    result = _validate_inputs(["one", "one"], {"one": "done"})
    assert result is False
    assert result is not True


def test_validate_inputs_missing_id_returns_false() -> None:
    """A missing task id in states causes _validate_inputs to return False."""
    result = _validate_inputs(["one", "two"], {"one": "done"})
    assert result is False
    assert result is not True


def test_validate_inputs_unrecognized_state_returns_false() -> None:
    """An unrecognized state value causes _validate_inputs to return False."""
    result = _validate_inputs(["one"], {"one": "cancelled"})
    assert result is False
    assert result is not True


def test_validate_inputs_valid_returns_true() -> None:
    """Valid inputs cause _validate_inputs to return True."""
    result = _validate_inputs(["one", "two"], {"one": "done", "two": "running"})
    assert result is True
