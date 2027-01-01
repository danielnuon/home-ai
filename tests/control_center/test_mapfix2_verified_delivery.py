"""Verified delivery: hw12et-real-config in mini-health, wn6i-rate-types in weekly."""

from control_center.routes.build_progress import live_progress, load_build_progress
from tests.control_center.test_live_build_map import _make_queue


def test_hw12et_real_config_in_mini_health_and_wn6i_rate_types_in_weekly() -> None:
    """hw12et-real-config belongs to mini-health and wn6i-rate-types belongs to weekly."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    by_id = {m.id: m for m in plan.roadmap.milestones}
    assert "hw12et-real-config" in by_id["mini-health"].tasks
    assert "wn6i-rate-types" in by_id["weekly"].tasks


def test_partial_evidence_keeps_building() -> None:
    """All-done except two in review keeps both milestones building."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    bt = {
        t: "done"
        for m in plan.roadmap.milestones
        for t in m.tasks
        if m.id in ("mini-health", "weekly")
    }
    bt["hw12et-real-config"] = "review"
    bt["wn6i-rate-types"] = "review"
    result = live_progress(
        plan, _make_queue(build_tasks=bt, build_counts={"done": 42, "review": 2})
    )
    assert result.roadmap is not None
    r = {m.id: m for m in result.roadmap.milestones}
    assert r["mini-health"].state == "building"
    assert r["weekly"].state == "building"


def test_complete_hw_stays_verify_while_weekly_done() -> None:
    """All tasks done: hardware stays verify, weekly becomes done."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    bt = {
        t: "done"
        for m in plan.roadmap.milestones
        for t in m.tasks
        if m.id in ("mini-health", "weekly")
    }
    result = live_progress(plan, _make_queue(build_tasks=bt, build_counts={"done": 44}))
    assert result.roadmap is not None
    r = {m.id: m for m in result.roadmap.milestones}
    assert r["mini-health"].state == "verify"
    assert r["weekly"].state == "done"


def test_stale_evidence_preserves_original_states() -> None:
    """stale=True keeps both milestones at their original planned states."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    by_id = {m.id: m for m in plan.roadmap.milestones}
    orig_hw, orig_wn = by_id["mini-health"].state, by_id["weekly"].state
    bt = {
        t: "done"
        for m in plan.roadmap.milestones
        for t in m.tasks
        if m.id in ("mini-health", "weekly")
    }
    result = live_progress(plan, _make_queue(build_tasks=bt, build_counts={"done": 44}, stale=True))
    assert result.roadmap is not None
    r = {m.id: m for m in result.roadmap.milestones}
    assert r["mini-health"].state == orig_hw
    assert r["weekly"].state == orig_wn
    assert by_id["mini-health"].state == orig_hw
    assert by_id["weekly"].state == orig_wn
