"""Factory delivery: exercise live_progress with evidence-state task lists.

Tests live_progress(load_build_progress(), queue) using _make_queue from
test_live_build_map, verifying evidence task presence and state transitions.
"""

from collections import Counter

from control_center.routes.build_progress import live_progress, load_build_progress
from tests.control_center.test_live_build_map import _make_queue

MIDS: tuple[str, str, str] = ("comparison", "replay", "image")
EIDS: tuple[str, str, str] = (
    "f2rep9t-finite-values",
    "pr5f-replay-records",
    "md5b-media-real-answer",
)


def test_all_done_shows_verify_with_activity() -> None:
    """All-done queue produces verify for every milestone with tasks."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    by_id = {m.id: m for m in plan.roadmap.milestones}
    for mid, eid in zip(MIDS, EIDS, strict=True):
        assert eid in by_id[mid].tasks
    states: dict[str, str] = {t: "done" for m in plan.roadmap.milestones for t in m.tasks}
    queue = _make_queue(build_tasks=states, build_counts={"done": len(states)})
    result = live_progress(plan, queue)
    assert result.roadmap is not None
    r = {m.id: m for m in result.roadmap.milestones}
    for mid in MIDS:
        assert r[mid].state == "verify"
        assert r[mid].activity != ""


def test_one_in_review_requires_building_for_all_three() -> None:
    """One evidence id in review requires building for all three milestones."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    states: dict[str, str] = {t: "done" for m in plan.roadmap.milestones for t in m.tasks}
    for eid in EIDS:
        states[eid] = "review"
    queue = _make_queue(build_tasks=states, build_counts=Counter(states.values()).copy())
    result = live_progress(plan, queue)
    assert result.roadmap is not None
    r = {m.id: m for m in result.roadmap.milestones}
    for mid in MIDS:
        assert r[mid].state == "building"


def test_evidence_keys_omitted_preserves_original_state() -> None:
    """Omitting the three evidence keys keeps original state and empty activity."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    by_id = {m.id: m for m in plan.roadmap.milestones}
    states: dict[str, str] = {
        t: "done" for m in plan.roadmap.milestones for t in m.tasks if t not in EIDS
    }
    queue = _make_queue(build_tasks=states, build_counts=Counter(states.values()).copy())
    result = live_progress(plan, queue)
    assert result.roadmap is not None
    r = {m.id: m for m in result.roadmap.milestones}
    for mid in MIDS:
        assert r[mid].state == by_id[mid].state
        assert r[mid].activity == ""


def test_original_plan_has_empty_activity() -> None:
    """The original plan still has empty activity on affected rows."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    by_id = {m.id: m for m in plan.roadmap.milestones}
    for mid, eid in zip(MIDS, EIDS, strict=True):
        assert eid in by_id[mid].tasks
        assert by_id[mid].activity == ""
