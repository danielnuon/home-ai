"""Overlay live queue state onto the real build_progress plan milestones.

Imports _make_queue from the existing test module and verifies milestone
state transitions driven by real milestone task lists.
"""

from control_center.routes.build_progress import live_progress, load_build_progress
from tests.control_center.test_live_build_map import _make_queue


def test_live_progress_overlay_on_real_plan() -> None:
    """All-done queue produces verify for every milestone with tasks."""
    plan = load_build_progress()
    by_id = {m.id: m for m in plan.roadmap.milestones}

    assert "se5-store-seed-result" in by_id["seeds"].tasks
    assert "se8dt-night-only" in by_id["seeds"].tasks
    assert "df1e-recovery-evidence" in by_id["low-risk"].tasks
    assert "df1o2t-probe-limits" in by_id["low-risk"].tasks
    assert by_id["review"].tasks == []

    states = {k: "done" for m in plan.roadmap.milestones for k in m.tasks}
    queue = _make_queue(build_tasks=states, build_counts={"done": len(states)})
    result = live_progress(plan, queue)

    expected = {
        "low-risk": "verify",
        "comparison": "verify",
        "seeds": "verify",
        "repo-map": "verify",
        "quality-brake": "verify",
        "retry-trial": "verify",
        "speech": "verify",
    }
    result_by_id = {m.id: m for m in result.roadmap.milestones}
    for mid, exp_state in expected.items():
        assert result_by_id[mid].state == exp_state

    states["df1e-recovery-evidence"] = "running"
    queue2 = _make_queue(build_tasks=states, build_counts={"done": len(states) - 1, "running": 1})
    result2 = live_progress(plan, queue2)

    result2_by_id = {m.id: m for m in result2.roadmap.milestones}
    assert result2_by_id["low-risk"].state == "building"
    assert by_id["low-risk"].state == "waiting"
