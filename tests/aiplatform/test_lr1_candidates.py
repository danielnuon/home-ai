"""Tests for local_review.pick_reviewer, coder_of and candidates."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr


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
    t = task("a", history=[{"ok": True}])
    assert lr.coder_of(t) == lr.DEFAULT_CODER


def test_coder_of_ok_empty_model() -> None:
    """An ok entry with an empty model gives DEFAULT_CODER."""
    t = task("a", history=[{"ok": True, "model": ""}])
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
    review = task("rv-a", job="review", state="running")
    tasks = [a, review]
    result = lr.candidates(tasks, {})
    assert result == ["a"]


def test_candidates_room_two_running() -> None:
    """Two running review tasks leave []."""
    a = task("a")
    b = task("b")
    r1 = task("rv-a", job="review", state="running")
    r2 = task("rv-b", job="review", state="running")
    tasks = [a, b, r1, r2]
    result = lr.candidates(tasks, {})
    assert result == []


def test_candidates_room_done_review() -> None:
    """A done review task takes no room."""
    a = task("a")
    review = task("rv-a", job="review", state="done")
    tasks = [a, review]
    result = lr.candidates(tasks, {})
    assert result == ["a"]


# ── candidates: disqualifying cases (each gives []) ────────────────────────


def test_disqualify_data_class_internal() -> None:
    """Test that the case disqualifies."""
    a = task("a", data_class="internal")
    assert lr.candidates([a], {}) == []


def test_disqualify_data_class_none() -> None:
    """Test that the case disqualifies."""
    a = task("a", data_class=None)
    assert lr.candidates([a], {}) == []


def test_disqualify_was_private() -> None:
    """Test that the case disqualifies."""
    a = task("a", was_private=True)
    assert lr.candidates([a], {}) == []


def test_disqualify_branch_none() -> None:
    """Test that the case disqualifies."""
    a = task("a", branch=None)
    assert lr.candidates([a], {}) == []


def test_disqualify_state_blocked() -> None:
    """Test that the case disqualifies."""
    a = task("a", state="blocked")
    assert lr.candidates([a], {}) == []


def test_disqualify_state_done_no_frontier() -> None:
    """Test that the case disqualifies."""
    a = task("a", state="done")
    assert lr.candidates([a], {}) == []


def test_disqualify_state_cancelled_no_frontier() -> None:
    """Test that the case disqualifies."""
    a = task("a", state="cancelled")
    assert lr.candidates([a], {}) == []


def test_disqualify_job_draft() -> None:
    """Test that the case disqualifies."""
    a = task("a", job="draft")
    assert lr.candidates([a], {}) == []


def test_disqualify_local_review_no_sha() -> None:
    """A local_review when the task has no sha."""
    a = task("a", local_review={"sha": "abc"})
    assert lr.candidates([a], {}) == []


def test_disqualify_local_review_own_sha() -> None:
    """A local_review with the task's own sha."""
    a = task("a", local_review={"sha": "xyz"}, sha="xyz")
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
