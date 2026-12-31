"""Verify that factory trials cannot be marked done by merged patches alone.

Tests that milestones requiring live trials stay out of done state even when
all their release-task ids are simulated as merged, using live_progress and
milestone_status from the real modules.
"""

import json
from datetime import UTC, datetime

from control_center.backends.build_milestones import milestone_status
from control_center.backends.local_queue import empty
from control_center.contract.build_progress import (
    BuildFocus,
    BuildMilestone,
    BuildProgress,
    BuildRoadmap,
)
from control_center.contract.local_queue import LocalQueueOverview
from control_center.routes.build_progress import live_progress

TRIAL_MILESTONES = {
    "low-risk": {
        "tasks": [
            "df1e-recovery-evidence",
            "df1f-recovery-request",
            "df1h-recovery-step",
            "df1it-pass-restart",
            "df1st-watched-reply",
            "df1tt-watch-success",
            "df1ut-watch-entry",
            "df1ot-probe-proof",
            "df1pt-stale-approval",
            "df1qt-snapshot-evidence",
        ],
    },
    "seeds": {
        "tasks": [
            "se5-store-seed-result",
            "se6a-isolate-review",
            "se6b-index-call",
            "se6c-queue-fixture",
            "se6d-plan-night",
            "se6e-ready-state",
            "se6ft-ready-review",
            "se6gt-rotation",
            "se5et-write-boundary",
            "se5gt-seed-identity",
            "se7a-count-once",
            "se7bt-brake-retries",
            "se7ct-complete-window",
        ],
    },
    "comparison": {
        "tasks": [
            "df2b-blind-keys",
            "df2c-audit-totals",
            "df2d-attempt-cost",
            "df2et-compare-journey",
        ],
    },
    "repo-map": {
        "tasks": [
            "rm1-signatures",
            "rm2-repo-map",
            "rm2-repo-map-f1",
            "rm2-repo-map-f1-f1",
            "rm3at-package-boundary",
            "rm3bt-regular-source",
            "rm4at-bounded-source",
            "rm4dt-root-alias",
            "df3a-approved-topics",
            "df3b-architect-inputs",
            "df3ct-topic-order",
            "df3dt-context-budget",
            "df3e-review-lessons",
        ],
    },
    "retry-trial": {
        "tasks": [
            "dh0a-reading-list",
            "dh0b-budget-measure",
            "dh0ct-arrival-budget",
            "dh0dt-work-budget",
            "dh0e-failure-next",
            "dh0ft-lineage-retry",
        ],
    },
}


def _make_queue(
    *,
    available: bool = True,
    problem: str | None = None,
    stale: bool = False,
    updated: datetime = datetime(2026, 12, 27, 10, 0, tzinfo=UTC),
    build_counts: dict[str, int] | None = None,
    build_tasks: dict[str, str] | None = None,
) -> LocalQueueOverview:
    """Build a LocalQueueOverview from the empty template with overrides."""
    base = empty("absent").model_copy(
        update={
            "available": available,
            "problem": problem,
            "stale": stale,
            "updated": updated,
            "build_counts": build_counts,
            "build_tasks": build_tasks,
        },
    )
    return base


def _make_plan() -> BuildProgress:
    """A version-1 roadmap with the trial milestones for the live join tests."""
    milestones = [
        BuildMilestone(
            id="low-risk",
            group="Independent development",
            scope="full",
            title="Prove low-risk changes can merge safely",
            state="waiting",
            detail="The factory must merge ten low-risk items unaided.",
            evidence="Factory F1 · exit trial",
            tasks=[
                "df1e-recovery-evidence",
                "df1f-recovery-request",
                "df1h-recovery-step",
                "df1it-pass-restart",
                "df1st-watched-reply",
                "df1tt-watch-success",
                "df1ut-watch-entry",
                "df1ot-probe-proof",
                "df1pt-stale-approval",
                "df1qt-snapshot-evidence",
            ],
        ),
        BuildMilestone(
            id="seeds",
            group="Independent development",
            scope="full",
            title="Measure known defects caught",
            state="building",
            detail="Run at least 15 saved defects in isolation.",
            evidence="Factory F1 · se1",
            tasks=[
                "se5-store-seed-result",
                "se6a-isolate-review",
                "se6b-index-call",
                "se6c-queue-fixture",
                "se6d-plan-night",
                "se6e-ready-state",
                "se6ft-ready-review",
                "se6gt-rotation",
                "se5et-write-boundary",
                "se5gt-seed-identity",
                "se7a-count-once",
                "se7bt-brake-retries",
                "se7ct-complete-window",
            ],
        ),
        BuildMilestone(
            id="comparison",
            group="Independent development",
            scope="full",
            title="Compare two review approaches",
            state="waiting",
            detail="Compare 20 blinded changes for defects.",
            evidence="Factory F2 · comparison",
            tasks=[
                "df2b-blind-keys",
                "df2c-audit-totals",
                "df2d-attempt-cost",
                "df2et-compare-journey",
            ],
        ),
        BuildMilestone(
            id="repo-map",
            group="Independent development",
            scope="full",
            title="Give the planner a repository map",
            state="building",
            detail="Summarize current code signatures and files.",
            evidence="Factory F3 · rm1",
            tasks=[
                "rm1-signatures",
                "rm2-repo-map",
                "rm2-repo-map-f1",
                "rm2-repo-map-f1-f1",
                "rm3at-package-boundary",
                "rm3bt-regular-source",
                "rm4at-bounded-source",
                "rm4dt-root-alias",
                "df3a-approved-topics",
                "df3b-architect-inputs",
                "df3ct-topic-order",
                "df3dt-context-budget",
                "df3e-review-lessons",
            ],
        ),
        BuildMilestone(
            id="retry-trial",
            group="Recovery and maintenance",
            scope="full",
            title="Prove recovery stays bounded",
            state="verify",
            detail="Force budget, path and overflow failures.",
            evidence="Recovery H0 · exit trial",
            tasks=[
                "dh0a-reading-list",
                "dh0b-budget-measure",
                "dh0ct-arrival-budget",
                "dh0dt-work-budget",
                "dh0e-failure-next",
                "dh0ft-lineage-retry",
            ],
        ),
    ]
    roadmap = BuildRoadmap(
        version=1,
        milestones=milestones,
        reported=None,
    )
    return BuildProgress(
        updated="2026-12-27",
        focus=BuildFocus(
            phase="2",
            slice="2.1",
            title="Connecting Brain, vault notes and the local queue",
            note="The review queue is being worked through.",
        ),
        next=["Finish job pickup"],
        phases=[],
        roadmap=roadmap,
    )


def _all_done_queue() -> LocalQueueOverview:
    """Queue with every trial task marked done."""
    all_tasks: dict[str, str] = {}
    for info in TRIAL_MILESTONES.values():
        for task_id in info["tasks"]:
            all_tasks[task_id] = "done"
    return _make_queue(build_counts=all_tasks, build_tasks=all_tasks)


def _one_running_queue() -> LocalQueueOverview:
    """Queue with one low-risk task running, rest done."""
    all_tasks: dict[str, str] = {}
    for info in TRIAL_MILESTONES.values():
        for task_id in info["tasks"]:
            all_tasks[task_id] = "done"
    all_tasks["df1e-recovery-evidence"] = "running"
    return _make_queue(build_counts=all_tasks, build_tasks=all_tasks)


def test_trial_milestones_not_done_when_all_tasks_merged() -> None:
    """All tasks done but milestones stay out of done because they need live trials."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    milestones = result.roadmap.milestones
    by_id = {m.id: m for m in milestones}
    for name in TRIAL_MILESTONES:
        ms = by_id[name]
        assert ms.state != "done", f"{name} should not be done"


def test_trial_milestones_stay_verify_or_building_when_all_done() -> None:
    """Simulating every task done leaves milestones at verify or building."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    milestones = result.roadmap.milestones
    by_id = {m.id: m for m in milestones}
    for name in TRIAL_MILESTONES:
        ms = by_id[name]
        assert ms.state in ("verify", "building"), f"{name} unexpected state {ms.state}"


def test_low_risk_in_progress_while_task_running() -> None:
    """Low-risk shows building while a recognized code task is running."""
    plan = _make_plan()
    queue = _one_running_queue()
    result = live_progress(plan, queue)
    by_id = {m.id: m for m in result.roadmap.milestones}
    low_risk = by_id["low-risk"]
    assert low_risk.state == "building"


def test_low_risk_remains_verify_after_all_merged() -> None:
    """Low-risk stays verify (not done) after all its tasks are merged."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    by_id = {m.id: m for m in result.roadmap.milestones}
    low_risk = by_id["low-risk"]
    assert low_risk.state == "verify"


def test_milestone_status_verify_finish_does_not_promote_to_done() -> None:
    """milestone_status with finish=verify returns verify when all tasks done."""
    for name, info in TRIAL_MILESTONES.items():
        task_ids = info["tasks"]
        states = {tid: "done" for tid in task_ids}
        new_state, _ = milestone_status(task_ids, states, "building", "verify")
        assert new_state != "done", f"{name} should not reach done"
        assert new_state == "verify", f"{name} should reach verify"


def test_milestone_status_verify_finish_from_verify_state() -> None:
    """retry-trial starts at verify and stays verify when all tasks done."""
    task_ids = TRIAL_MILESTONES["retry-trial"]["tasks"]
    states = {tid: "done" for tid in task_ids}
    new_state, _ = milestone_status(task_ids, states, "verify", "verify")
    assert new_state == "verify"


def test_no_private_task_ids_in_serialized_model() -> None:
    """Serialized plan contains no private task ids in Brain model output."""
    plan = _make_plan()
    dump = json.loads(plan.model_dump_json())
    milestones = dump.get("roadmap", {}).get("milestones", [])
    for m in milestones:
        assert "tasks" not in m, f"milestone {m['id']} should not have tasks in serialization"
        assert "finish" not in m, f"milestone {m['id']} should not have finish in serialization"


def test_live_progress_unavailable_queue_returns_baseline() -> None:
    """Unavailable queue returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(available=False)
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_problem_queue_returns_baseline() -> None:
    """Queue with a problem returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(problem="some issue")
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_stale_queue_returns_baseline() -> None:
    """Stale queue returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(stale=True)
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_no_counts_queue_returns_baseline() -> None:
    """Queue with no build counts returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(build_counts=None, build_tasks={"alpha": "done"})
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_empty_tasks_queue_returns_baseline() -> None:
    """Queue with empty build_tasks returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(build_counts={"alpha": 1}, build_tasks={})
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_preserves_original_plan() -> None:
    """live_progress does not mutate the original plan."""
    plan = _make_plan()
    plan_copy = plan.model_dump()
    queue = _all_done_queue()
    _ = live_progress(plan, queue)
    assert plan.model_dump() == plan_copy


def test_trial_milestone_ids_are_stable_and_unique() -> None:
    """Trial milestone ids are unique lowercase hyphen strings."""
    ids = [m.id for m in _make_plan().roadmap.milestones]
    assert len(ids) == len(set(ids))
    for mid in ids:
        assert mid.replace("-", "").isalnum()


def test_trial_milestones_have_nonblank_fields() -> None:
    """Each trial milestone has nonblank group, title, detail, and evidence."""
    for m in _make_plan().roadmap.milestones:
        assert m.group.strip()
        assert m.title.strip()
        assert m.detail.strip()
        assert m.evidence.strip()


def test_trial_milestones_have_valid_state() -> None:
    """Milestone states are in the allowed set."""
    allowed = {"done", "building", "waiting", "verify", "unplanned"}
    for m in _make_plan().roadmap.milestones:
        assert m.state in allowed


def test_trial_milestones_have_valid_scope() -> None:
    """Milestone scopes are in the allowed set."""
    allowed = {"first", "full", "later"}
    for m in _make_plan().roadmap.milestones:
        assert m.scope in allowed


def test_trial_milestones_have_empty_activity_on_baseline() -> None:
    """Milestones have empty activity on the baseline plan."""
    for m in _make_plan().roadmap.milestones:
        assert m.activity == ""


def test_trial_milestones_have_default_finish() -> None:
    """Trial milestones default finish to verify (not done)."""
    for m in _make_plan().roadmap.milestones:
        assert m.finish == "verify"


def test_trial_milestones_have_nonempty_tasks() -> None:
    """All trial milestones have nonempty task lists."""
    for m in _make_plan().roadmap.milestones:
        assert m.tasks, f"{m.id} should have tasks"


def test_all_trial_tasks_are_unique() -> None:
    """Flattened task ids across all trial milestones are unique."""
    all_tasks: list[str] = []
    for m in _make_plan().roadmap.milestones:
        all_tasks.extend(m.tasks)
    assert len(all_tasks) == len(set(all_tasks))


def test_live_progress_with_problem_returns_baseline() -> None:
    """Queue with problem returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(problem="broken")
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_no_updated_queue_returns_baseline() -> None:
    """Queue with no updated timestamp returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(updated=None)
    result = live_progress(plan, queue)
    assert result is plan


def test_live_progress_no_tasks_queue_returns_baseline() -> None:
    """Queue with no build_tasks returns the plan unchanged."""
    plan = _make_plan()
    queue = _make_queue(build_counts={"a": 1}, build_tasks=None)
    result = live_progress(plan, queue)
    assert result is plan


def test_trial_milestones_activity_when_all_done() -> None:
    """Activity text is present when all tasks are done on trial milestones."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    for m in result.roadmap.milestones:
        if m.state in ("verify", "building"):
            assert m.activity, f"{m.id} should have activity text"


def test_milestone_status_empty_tasks_returns_current() -> None:
    """milestone_status with no tasks returns the current state unchanged."""
    new_state, activity = milestone_status([], {}, "building", "verify")
    assert new_state == "building"
    assert activity == ""


def test_milestone_status_done_task_state_returns_current() -> None:
    """milestone_status with current=done returns done unchanged."""
    new_state, activity = milestone_status(["t1"], {"t1": "done"}, "done", "done")
    assert new_state == "done"
    assert activity == ""


def test_milestone_status_invalid_finish_returns_current() -> None:
    """milestone_status with invalid finish returns current unchanged."""
    new_state, activity = milestone_status(
        ["t1"],
        {"t1": "done"},
        "building",
        "invalid",
    )
    assert new_state == "building"
    assert activity == ""


def test_milestone_status_partial_tasks_building() -> None:
    """milestone_status with some done and some running returns building."""
    new_state, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "running"},
        "building",
        "verify",
    )
    assert new_state == "building"
    assert activity, "should have activity text"


def test_milestone_status_all_done_verify_finish() -> None:
    """milestone_status with all done and verify finish returns verify."""
    new_state, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "done"},
        "building",
        "verify",
    )
    assert new_state == "verify"
    assert activity, "should have activity text"


def test_milestone_status_all_done_done_finish() -> None:
    """milestone_status with all done and done finish returns done."""
    new_state, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "done"},
        "building",
        "done",
    )
    assert new_state == "done"
    assert activity, "should have activity text"


def test_milestone_status_pending_tasks_building() -> None:
    """milestone_status with pending tasks returns building."""
    new_state, _ = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "pending"},
        "building",
        "verify",
    )
    assert new_state == "building"


def test_milestone_status_blocked_tasks_building() -> None:
    """milestone_status with blocked tasks returns building."""
    new_state, _ = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "blocked"},
        "building",
        "verify",
    )
    assert new_state == "building"


def test_milestone_status_review_tasks_building() -> None:
    """milestone_status with review tasks returns building."""
    new_state, _ = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "review"},
        "building",
        "verify",
    )
    assert new_state == "building"


def test_milestone_status_all_pending_returns_current() -> None:
    """milestone_status with all pending tasks returns current state."""
    new_state, _ = milestone_status(
        ["t1", "t2"],
        {"t1": "pending", "t2": "pending"},
        "building",
        "verify",
    )
    assert new_state == "building"


def test_milestone_status_unplanned_with_pending_returns_waiting() -> None:
    """milestone_status with unplanned current and pending tasks returns waiting."""
    new_state, _ = milestone_status(
        ["t1", "t2"],
        {"t1": "pending", "t2": "pending"},
        "unplanned",
        "verify",
    )
    assert new_state == "waiting"


def test_milestone_status_activity_includes_done_count() -> None:
    """Activity text includes the done count when tasks are done."""
    _, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "done"},
        "building",
        "verify",
    )
    assert "2 of 2 tasks done" in activity


def test_milestone_status_activity_includes_review_count() -> None:
    """Activity text includes review count when tasks are in review."""
    _, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "review"},
        "building",
        "verify",
    )
    assert "1 in review" in activity


def test_milestone_status_activity_includes_running_count() -> None:
    """Activity text includes running count when tasks are running."""
    _, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "running"},
        "building",
        "verify",
    )
    assert "1 running" in activity


def test_milestone_status_activity_includes_pending_count() -> None:
    """Activity text includes pending count when tasks are pending."""
    _, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "pending"},
        "building",
        "verify",
    )
    assert "1 pending" in activity


def test_milestone_status_activity_includes_blocked_count() -> None:
    """Activity text includes blocked count when tasks are blocked."""
    _, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "blocked"},
        "building",
        "verify",
    )
    assert "1 blocked" in activity


def test_milestone_status_multiple_states_in_activity() -> None:
    """Activity text includes counts for multiple non-done states."""
    _, activity = milestone_status(
        ["t1", "t2", "t3", "t4"],
        {"t1": "done", "t2": "review", "t3": "running", "t4": "pending"},
        "building",
        "verify",
    )
    assert "1 of 4 tasks done" in activity
    assert "1 in review" in activity
    assert "1 running" in activity
    assert "1 pending" in activity


def test_milestone_status_missing_task_returns_current() -> None:
    """milestone_status with a missing task in states returns current unchanged."""
    new_state, activity = milestone_status(
        ["t1", "t2"],
        {"t1": "done"},
        "building",
        "verify",
    )
    assert new_state == "building"
    assert activity == ""


def test_milestone_status_invalid_state_returns_current() -> None:
    """milestone_status with an invalid queue state returns current unchanged."""
    new_state, activity = milestone_status(
        ["t1"],
        {"t1": "invalid_state"},
        "building",
        "verify",
    )
    assert new_state == "building"
    assert activity == ""


def test_milestone_status_duplicate_tasks_returns_current() -> None:
    """milestone_status with duplicate task ids returns current unchanged."""
    new_state, activity = milestone_status(
        ["t1", "t1"],
        {"t1": "done"},
        "building",
        "verify",
    )
    assert new_state == "building"
    assert activity == ""


def test_live_progress_with_review_task_updates_activity() -> None:
    """live_progress adds activity text when a task is in review."""
    plan = _make_plan()
    queue = _one_running_queue()
    result = live_progress(plan, queue)
    by_id = {m.id: m for m in result.roadmap.milestones}
    low_risk = by_id["low-risk"]
    assert low_risk.activity, "low-risk should have activity text"


def test_live_progress_reported_timestamp_set() -> None:
    """live_progress sets the reported timestamp on the roadmap."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    assert result.roadmap.reported is not None


def test_live_progress_no_activity_returns_baseline() -> None:
    """live_progress returns baseline when no milestone gets activity."""
    plan = _make_plan()
    queue = _make_queue(build_counts={}, build_tasks={})
    result = live_progress(plan, queue)
    assert result is plan


def test_trial_milestone_tasks_not_in_serialized_model() -> None:
    """Task lists are excluded from the serialized model for all trial milestones."""
    plan = _make_plan()
    dump = json.loads(plan.model_dump_json())
    milestones = dump.get("roadmap", {}).get("milestones", [])
    for m in milestones:
        assert "tasks" not in m, f"{m['id']} tasks should be excluded"


def test_trial_milestone_finish_not_in_serialized_model() -> None:
    """Finish field is excluded from the serialized model for all trial milestones."""
    plan = _make_plan()
    dump = json.loads(plan.model_dump_json())
    milestones = dump.get("roadmap", {}).get("milestones", [])
    for m in milestones:
        assert "finish" not in m, f"{m['id']} finish should be excluded"


def test_live_progress_roadmap_reported_is_none_on_baseline() -> None:
    """The roadmap reported field is None on the baseline plan."""
    plan = _make_plan()
    assert plan.roadmap.reported is None


def test_live_progress_roadmap_reported_set_on_update() -> None:
    """The roadmap reported field is set after live_progress updates."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    assert result.roadmap.reported is not None


def test_trial_milestones_in_progress_state() -> None:
    """Trial milestones start in building or waiting, not done."""
    for m in _make_plan().roadmap.milestones:
        assert m.state in ("building", "waiting", "verify"), f"{m.id} should not start done"


def test_trial_milestone_tasks_flattened_unique() -> None:
    """All trial milestone tasks are unique when flattened."""
    all_tasks: list[str] = []
    for m in _make_plan().roadmap.milestones:
        all_tasks.extend(m.tasks)
    assert len(all_tasks) == len(set(all_tasks))


def test_trial_milestones_have_valid_ids() -> None:
    """Trial milestone ids match the lowercase-hyphen pattern."""
    import re

    pattern = re.compile(r"[a-z][a-z0-9-]*")
    for m in _make_plan().roadmap.milestones:
        assert pattern.fullmatch(m.id), f"id {m.id} does not match pattern"


def test_trial_milestones_have_valid_task_ids() -> None:
    """All trial milestone task ids match the allowed pattern."""
    import re

    pattern = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
    for m in _make_plan().roadmap.milestones:
        for tid in m.tasks:
            assert pattern.fullmatch(tid), f"task id {tid} does not match pattern"


def test_live_progress_with_all_tasks_done_updates_all_milestones() -> None:
    """live_progress updates all trial milestones when all their tasks are done."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    by_id = {m.id: m for m in result.roadmap.milestones}
    for name in TRIAL_MILESTONES:
        ms = by_id[name]
        assert ms.activity, f"{name} should have activity text"


def test_live_progress_milestone_states_after_all_done() -> None:
    """Milestone states after all tasks done are verify or building, not done."""
    plan = _make_plan()
    queue = _all_done_queue()
    result = live_progress(plan, queue)
    by_id = {m.id: m for m in result.roadmap.milestones}
    for name in TRIAL_MILESTONES:
        ms = by_id[name]
        assert ms.state != "done", f"{name} should not be done"
        assert ms.state in ("verify", "building"), f"{name} unexpected state {ms.state}"


def test_live_progress_queue_with_problem_no_update() -> None:
    """live_progress does not update when queue has a problem."""
    plan = _make_plan()
    queue = _make_queue(problem="test issue")
    result = live_progress(plan, queue)
    assert result is plan


def test_milestone_status_verify_from_waiting_state() -> None:
    """milestone_status promotes waiting milestone to verify when all done."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "done"},
        "waiting",
        "verify",
    )
    assert new_state == "verify"


def test_milestone_status_verify_from_building_state() -> None:
    """milestone_status promotes building milestone to verify when all done."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "done"},
        "building",
        "verify",
    )
    assert new_state == "verify"


def test_milestone_status_verify_from_verify_state() -> None:
    """milestone_status keeps verify milestone at verify when all done."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "done"},
        "verify",
        "verify",
    )
    assert new_state == "verify"


def test_milestone_status_done_promotes_to_done() -> None:
    """milestone_status with done finish promotes to done when all tasks done."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "done"},
        "building",
        "done",
    )
    assert new_state == "done"


def test_milestone_status_done_finish_not_all_done_stays_building() -> None:
    """milestone_status with done finish but not all done stays building."""
    new_state, _ = milestone_status(
        ["t1", "t2"],
        {"t1": "done", "t2": "running"},
        "building",
        "done",
    )
    assert new_state == "building"


def test_milestone_status_unplanned_current_with_done_tasks() -> None:
    """milestone_status with unplanned current and all done tasks returns verify."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "done"},
        "unplanned",
        "verify",
    )
    assert new_state == "verify"


def test_milestone_status_unplanned_current_with_done_tasks_done_finish() -> None:
    """milestone_status unplanned with done finish returns done when all done."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "done"},
        "unplanned",
        "done",
    )
    assert new_state == "done"


def test_milestone_status_unplanned_current_with_pending_tasks() -> None:
    """milestone_status unplanned with pending tasks returns waiting."""
    new_state, _ = milestone_status(
        ["t1"],
        {"t1": "pending"},
        "unplanned",
        "verify",
    )
    assert new_state == "waiting"
