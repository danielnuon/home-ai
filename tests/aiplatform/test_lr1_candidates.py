"""Tests for local_review.pick_reviewer, coder_of and candidates."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr
import pytest


def task(id: str, **over: object) -> dict[str, object]:
    """Build a task record with sensible defaults."""
    base: dict[str, object] = {
        "id": id,
        "job": "code",
        "data_class": "public",
        "branch": "local/" + id,
        "state": "review",
        "updated": "1",
    }
    base.update(over)
    return base


# ── pick_reviewer ──────────────────────────────────────────────────────────


def test_pick_reviewer_27b_loaded() -> None:
    """The 27B name loaded gives 'qwen3.6-27b'."""
    result = lr.pick_reviewer({"qwen3.6-27b"}, "other")
    assert result == "qwen3.6-27b"


def test_pick_reviewer_other_name_loaded() -> None:
    """Other names loaded give None."""
    result = lr.pick_reviewer({"some-other-model"}, "other")
    assert result is None


def test_pick_reviewer_own_repo() -> None:
    """The coder being the 27B's own repository gives None."""
    result = lr.pick_reviewer({"qwen3.6-27b"}, "mlx-community/Qwen3.6-27B-OptiQ-4bit")
    assert result is None


# ── coder_of ───────────────────────────────────────────────────────────────


def test_coder_of_newest_ok_wins() -> None:
    """Newest entry with ok true wins over an older one and over a newer failed one."""
    t = task(
        "a",
        history=[
            {"ok": True, "model": "old-model", "time": "1"},
            {"ok": False, "model": "newer-fail", "time": "3"},
            {"ok": True, "model": "newest-ok", "time": "2"},
        ],
    )
    assert lr.coder_of(t) == "newest-ok"


def test_coder_of_no_history() -> None:
    """No history gives DEFAULT_CODER."""
    t = task("a", history=[])
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_ok_missing_model() -> None:
    """An ok entry with a missing model gives DEFAULT_CODER."""
    t = task("a", history=[{"ok": True, "time": "1"}])
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_no_ok() -> None:
    """No ok entry gives DEFAULT_CODER."""
    t = task("a", history=[{"ok": False, "model": "fail", "time": "1"}])
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_empty_model() -> None:
    """An ok entry with an empty model gives DEFAULT_CODER."""
    t = task("a", history=[{"ok": True, "model": "", "time": "1"}])
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_number_model() -> None:
    """An ok entry with a number model gives DEFAULT_CODER."""
    t = task("a", history=[{"ok": True, "model": 3, "time": "1"}])
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_older_ok_with_newer_no_model() -> None:
    """Older ok entry with model 'old' and newer ok entry without model gives DEFAULT_CODER."""
    t = task(
        "a",
        history=[
            {"ok": True, "model": "old", "time": "1"},
            {"ok": True, "time": "2"},
        ],
    )
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_older_ok_with_newer_empty_model() -> None:
    """Older ok entry with model 'old' and newer ok entry with empty model gives DEFAULT_CODER."""
    t = task(
        "a",
        history=[
            {"ok": True, "model": "old", "time": "1"},
            {"ok": True, "model": "", "time": "2"},
        ],
    )
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_older_ok_with_newer_number_model() -> None:
    """Older ok entry with model 'old' and newer ok entry with number model gives DEFAULT_CODER."""
    t = task(
        "a",
        history=[
            {"ok": True, "model": "old", "time": "1"},
            {"ok": True, "model": 3, "time": "2"},
        ],
    )
    assert lr.coder_of(t) == lr.DEFAULT_CODER


# ── candidates: ordering ───────────────────────────────────────────────────


def test_candidates_order_fix_first() -> None:
    """A (updated 9, not in frontier), b (frontier fix) and c (done, frontier as_is).

    Give ['b', 'c'].
    """
    a = task("a", updated="9")
    b = task("b", state="review")
    c = task("c", state="done")
    tasks = [a, b, c]
    frontier = {
        "b": {"verdict": "fix"},
        "c": {"verdict": "as_is"},
    }
    result = lr.candidates(tasks, frontier)
    assert result == ["b", "c"]


def test_candidates_empty_frontier() -> None:
    """With an empty frontier, a and b in review give ['a', 'b']."""
    a = task("a")
    b = task("b")
    tasks = [a, b]
    result = lr.candidates(tasks, {})
    assert result == ["a", "b"]


# ── candidates: room ───────────────────────────────────────────────────────


def test_candidates_room_one_running() -> None:
    """One running review task leaves room for one."""
    a = task("a")
    review = task("rv-z", job="review", state="running", reviews="z")
    tasks = [a, review]
    result = lr.candidates(tasks, {})
    assert result == ["a"]


def test_candidates_room_two_running() -> None:
    """Two running review tasks leave []."""
    a = task("a")
    b = task("b")
    r1 = task("rv-y", job="review", state="running", reviews="y")
    r2 = task("rv-z", job="review", state="running", reviews="z")
    tasks = [a, b, r1, r2]
    result = lr.candidates(tasks, {})
    assert result == []


def test_candidates_room_done_review() -> None:
    """A done review task takes no room."""
    a = task("a")
    review = task("rv-z", job="review", state="done", reviews="z")
    tasks = [a, review]
    result = lr.candidates(tasks, {})
    assert result == ["a"]


# ── candidates: review task blocking (new cases) ───────────────────────────


def test_review_task_no_reviews_running() -> None:
    """rv-a without reviews, state running, a has sha: blocks."""
    a = task("a", sha="X")
    rv = task("rv-a", job="review", state="running")
    result = lr.candidates([a, rv], {})
    assert result == []


def test_review_task_no_reviews_done() -> None:
    """rv-a without reviews, state done, a has sha: blocks."""
    a = task("a", sha="X")
    rv = task("rv-a", job="review", state="done")
    result = lr.candidates([a, rv], {})
    assert result == []


def test_review_task_running_diff_sha() -> None:
    """rv-a in state running with reviews 'a' and review_sha != a's sha: blocks."""
    a = task("a", sha="X")
    rv = task("rv-a", job="review", state="running", reviews="a", review_sha="Y")
    result = lr.candidates([a, rv], {})
    assert result == []


def test_three_pending_reviews() -> None:
    """Tasks a and b with three pending reviews rv-x, rv-y, rv-z: []."""
    a = task("a")
    b = task("b")
    rx = task("rv-x", job="review", state="pending", reviews="x")
    ry = task("rv-y", job="review", state="pending", reviews="y")
    rz = task("rv-z", job="review", state="pending", reviews="z")
    result = lr.candidates([a, b, rx, ry, rz], {})
    assert result == []


# ── candidates: disqualifying cases (parametrized) ─────────────────────────


@pytest.mark.parametrize(
    "over",
    [
        pytest.param({"data_class": "internal"}, id="data_class_internal"),
        pytest.param({"data_class": None}, id="data_class_none"),
        pytest.param({"was_private": True}, id="was_private"),
        pytest.param({"branch": None}, id="branch_none"),
        pytest.param({"state": "blocked"}, id="state_blocked"),
        pytest.param({"state": "done"}, id="state_done_no_frontier"),
        pytest.param({"state": "cancelled"}, id="state_cancelled_no_frontier"),
        pytest.param({"job": "draft"}, id="job_draft"),
        pytest.param({"local_review": {"sha": "abc"}}, id="local_review_no_sha"),
        pytest.param({"local_review": {"sha": "xyz"}, "sha": "xyz"}, id="local_review_own_sha"),
    ],
)
def test_disqualify(over: dict[str, object]) -> None:
    """Parametrized disqualifying cases."""
    a = task("a", **over)
    assert lr.candidates([a], {}) == []


# ── candidates: frontier states that qualify ───────────────────────────────


def test_frontier_done_qualifies() -> None:
    """With a frontier record, state 'done' qualifies."""
    a = task("a", state="done")
    result = lr.candidates([a], {"a": {"verdict": "as_is"}})
    assert "a" in result


def test_frontier_cancelled_qualifies() -> None:
    """With a frontier record, state 'cancelled' qualifies."""
    a = task("a", state="cancelled")
    result = lr.candidates([a], {"a": {"verdict": "as_is"}})
    assert "a" in result


def test_frontier_superseded_qualifies() -> None:
    """With a frontier record, state 'superseded' qualifies."""
    a = task("a", state="superseded")
    result = lr.candidates([a], {"a": {"verdict": "as_is"}})
    assert "a" in result


def test_frontier_blocked_does_not_qualify() -> None:
    """With a frontier record, state 'blocked' does not qualify."""
    a = task("a", state="blocked")
    result = lr.candidates([a], {"a": {"verdict": "as_is"}})
    assert result == []


# ── candidates: job None and local_review for other sha ────────────────────


def test_job_none_qualifies() -> None:
    """Job None still qualifies."""
    a = task("a", job=None)
    result = lr.candidates([a], {})
    assert "a" in result


def test_local_review_other_sha_qualifies() -> None:
    """A local_review for another sha qualifies."""
    a = task("a", local_review={"sha": "other-sha"}, sha="xyz")
    result = lr.candidates([a], {})
    assert "a" in result


# ── candidates: review task blocking ───────────────────────────────────────


def test_review_task_reviews_match_same_sha() -> None:
    """rv-a with reviews 'a', review_sha X: a with sha X gives []."""
    a = task("a", sha="X")
    rv = task("rv-a", job="review", state="done", reviews="a", review_sha="X")
    result = lr.candidates([a, rv], {})
    assert result == []


def test_review_task_reviews_match_no_sha() -> None:
    """rv-a with reviews 'a', review_sha X: a without a sha gives []."""
    a = task("a")
    rv = task("rv-a", job="review", state="done", reviews="a", review_sha="X")
    result = lr.candidates([a, rv], {})
    assert result == []


def test_review_task_reviews_match_diff_sha() -> None:
    """rv-a with reviews 'a', review_sha X: a with sha Y gives ['a']."""
    a = task("a", sha="Y")
    rv = task("rv-a", job="review", state="done", reviews="a", review_sha="X")
    result = lr.candidates([a, rv], {})
    assert result == ["a"]


def test_review_task_reviews_z() -> None:
    """Same with reviews 'z' gives []."""
    a = task("a", sha="X")
    rv = task("rv-a", job="review", state="done", reviews="z", review_sha="X")
    result = lr.candidates([a, rv], {})
    assert result == []


def test_review_task_pending() -> None:
    """With state 'pending' gives []."""
    a = task("a", sha="X")
    rv = task("rv-a", job="review", state="pending", reviews="a", review_sha="X")
    result = lr.candidates([a, rv], {})
    assert result == []


# ── candidates: ties ───────────────────────────────────────────────────────


def test_candidates_ties_same_updated_id_order() -> None:
    """Two tasks with the same updated come in id order."""
    a = task("a", updated="5")
    b = task("b", updated="5")
    result = lr.candidates([a, b], {})
    assert result == ["a", "b"]


def test_candidates_ties_newer_updated_first() -> None:
    """A newer updated comes first."""
    a = task("a", updated="2026-01-01T00:00:00+00:00")
    b = task("b", updated="2026-01-02T00:00:00+00:00")
    result = lr.candidates([a, b], {})
    assert result == ["b", "a"]
