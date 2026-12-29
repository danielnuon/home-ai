"""Live build progress: join milestones to queue state without touching the cached release.

Synthetic tests for control_center.routes.build_progress.live_progress(plan, queue).
"""

from datetime import UTC, datetime

from control_center.backends.local_queue import empty
from control_center.contract.build_progress import (
    BuildFocus,
    BuildMilestone,
    BuildProgress,
    BuildRoadmap,
)
from control_center.contract.local_queue import LocalQueueOverview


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
        }
    )
    return base


def _make_plan() -> BuildProgress:
    """A version-1 roadmap with four milestones for the live join tests."""
    milestones = [
        BuildMilestone(
            id="ms1",
            group="group-a",
            scope="first",
            title="Alpha milestone",
            state="building",
            detail="building detail",
            evidence="ev1",
            tasks=["alpha"],
            finish="done",
        ),
        BuildMilestone(
            id="ms2",
            group="group-b",
            scope="full",
            title="Beta milestone",
            state="waiting",
            detail="waiting detail",
            evidence="ev2",
            tasks=["beta"],
        ),
        BuildMilestone(
            id="ms3",
            group="group-c",
            scope="later",
            title="Gone milestone",
            state="waiting",
            detail="waiting detail",
            evidence="ev3",
            tasks=["gone"],
        ),
        BuildMilestone(
            id="ms4",
            group="group-d",
            scope="later",
            title="Done milestone",
            state="done",
            detail="done detail",
            evidence="ev4",
            tasks=[],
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


# -- helpers that import inside the function so the module collects on the stub branch --


def _get_live_progress():
    """Import live_progress inside a helper for stub-safe collection."""
    from control_center.routes.build_progress import live_progress

    return live_progress


# -- main test: happy path with full queue --


def test_live_progress_updates_first_milestones_and_reports_updated() -> None:
    """First call: building milestone with alpha in review, beta done resulting in verify."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(
        build_counts={"alpha": 1, "beta": 2},
        build_tasks={"alpha": "review", "beta": "done"},
    )

    result = live_progress(plan, queue)

    milestones = result.roadmap.milestones

    # ms1: building milestone with alpha task -> stays building (alpha is in review)
    ms1 = milestones[0]
    assert ms1.id == "ms1"
    assert ms1.state == "building"
    assert "1 in review" in ms1.activity

    # ms2: waiting milestone with beta task -> stays waiting (beta is done, but milestone state is verify)
    ms2 = milestones[1]
    assert ms2.id == "ms2"
    assert ms2.state == "verify"

    # ms3: waiting milestone with "gone" task -> stays waiting (gone not in queue)
    ms3 = milestones[2]
    assert ms3.id == "ms3"
    assert ms3.state == "waiting"

    # ms4: already done milestone -> stays done
    ms4 = milestones[3]
    assert ms4.id == "ms4"
    assert ms4.state == "done"

    # reported equals queue.updated
    assert result.roadmap.reported == queue.updated


def test_live_progress_advances_alpha_to_done_on_second_call() -> None:
    """Second call with alpha done: milestone moves from building to done."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(
        build_counts={"alpha": 1, "beta": 2},
        build_tasks={"alpha": "done", "beta": "done"},
    )

    live_progress(plan, queue)

    # Second call with alpha done
    result = live_progress(plan, queue)
    milestones = result.roadmap.milestones
    ms1 = milestones[0]
    assert ms1.state == "done"


def test_live_progress_preserves_static_updated_and_original_plan() -> None:
    """The plan updated date is preserved; original plan is unchanged; first result unchanged."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    original_updated = plan.updated
    original_milestones = [(m.id, m.state, m.tasks, m.finish) for m in plan.roadmap.milestones]

    queue = _make_queue(
        build_counts={"alpha": 1, "beta": 2},
        build_tasks={"alpha": "review", "beta": "done"},
    )

    result1 = live_progress(plan, queue)
    result2 = live_progress(plan, queue)

    # plan.updated is preserved
    assert plan.updated == original_updated

    # original plan milestones unchanged
    current_milestones = [(m.id, m.state, m.tasks, m.finish) for m in plan.roadmap.milestones]
    assert current_milestones == original_milestones

    # first result unchanged on second call
    assert result1.roadmap.milestones[0].state == result2.roadmap.milestones[0].state


# -- edge cases: queue issues produce exactly baseline, reported None --


def test_live_progress_unavailable_queue_returns_baseline() -> None:
    """Unavailable queue -> exactly baseline, reported None."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(available=False, build_counts={"done": 1}, build_tasks={"alpha": "done"})

    result = live_progress(plan, queue)

    assert result.roadmap.milestones[0].state == "building"
    assert result.roadmap.milestones[1].state == "waiting"
    assert result.roadmap.milestones[2].state == "waiting"
    assert result.roadmap.milestones[3].state == "done"
    assert result.roadmap.reported is None


def test_live_progress_stale_queue_returns_baseline() -> None:
    """Stale queue -> exactly baseline, reported None."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(stale=True, build_counts={"done": 1}, build_tasks={"alpha": "done"})

    result = live_progress(plan, queue)

    assert result.roadmap.milestones[0].state == "building"
    assert result.roadmap.reported is None


def test_live_progress_problem_queue_returns_baseline() -> None:
    """Problem queue -> exactly baseline, reported None."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(
        problem="queue error", build_counts={"done": 1}, build_tasks={"alpha": "done"}
    )

    result = live_progress(plan, queue)

    assert result.roadmap.milestones[0].state == "building"
    assert result.roadmap.reported is None


def test_live_progress_no_updated_queue_returns_baseline() -> None:
    """No updated -> exactly baseline, reported None."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(updated=None, build_counts={"done": 1}, build_tasks={"alpha": "done"})

    result = live_progress(plan, queue)

    assert result.roadmap.milestones[0].state == "building"
    assert result.roadmap.reported is None


def test_live_progress_no_counts_queue_returns_baseline() -> None:
    """No build_counts -> exactly baseline, reported None."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(build_counts=None, build_tasks={"alpha": "done"})

    result = live_progress(plan, queue)

    assert result.roadmap.milestones[0].state == "building"
    assert result.roadmap.reported is None


def test_live_progress_empty_tasks_queue_returns_baseline() -> None:
    """Empty queue tasks -> exactly baseline, reported None."""
    live_progress = _get_live_progress()

    plan = _make_plan()
    queue = _make_queue(
        build_counts={"done": 1},
        build_tasks={},
    )

    result = live_progress(plan, queue)

    assert result.roadmap.milestones[0].state == "building"
    assert result.roadmap.reported is None
