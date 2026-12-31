"""Tests that a review night holds good and bad branches (lr9)."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr
import review_job

VERDICTS = {"bad1": "fix", "bad2": "rejected", "bad3": "fix", "good1": "as_is", "good2": "as_is"}
FRONTIER = {tid: {"id": tid, "verdict": found} for tid, found in VERDICTS.items()}


def branch(tid: str, updated: str = "2026-01-01") -> dict[str, Any]:
    """A finished code task that may be reviewed."""
    return {
        "id": tid,
        "job": "code",
        "data_class": "public",
        "branch": f"local/{tid}",
        "state": "review",
        "updated": updated,
    }


def review(tid: str, state: str = "running") -> dict[str, Any]:
    """A review task of ``tid``."""
    return {"id": review_job.review_id(tid), "job": "review", "state": state, "reviews": tid}


ALL = [branch(tid) for tid in ("new1", "good2", "good1", "bad3", "bad2", "bad1")]


def test_the_groups_take_turns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Known defects first, the longer group's remainder next, unjudged branches last."""
    monkeypatch.setattr(lr, "MAX_OPEN", 9)
    assert lr.candidates(ALL, FRONTIER) == ["bad1", "good1", "bad2", "good2", "bad3", "new1"]


def test_an_empty_queue_starts_one_of_each() -> None:
    """Two reviews run at once."""
    assert lr.candidates(ALL, FRONTIER) == ["bad1", "good1"]


@pytest.mark.parametrize("state", ["pending", "running"])
@pytest.mark.parametrize(
    ("busy", "chosen"), [("bad1", "good1"), ("good1", "bad1"), ("new1", "bad1")]
)
def test_the_free_place_goes_to_the_other_group(state: str, busy: str, chosen: str) -> None:
    """A long night stays balanced, whichever review ends first."""
    assert lr.candidates([*ALL, review(busy, state)], FRONTIER) == [chosen]


def test_a_finished_review_does_not_count() -> None:
    """Only reviews that are pending or running take a side."""
    assert lr.candidates([*ALL, review("bad1", "done")], FRONTIER) == ["bad2", "good1"]


def test_one_group_alone_fills_the_night() -> None:
    """Nothing waits for a group that has run out."""
    tasks = [branch("bad1"), branch("bad2"), review("bad3")]
    assert lr.candidates(tasks, FRONTIER) == ["bad1"]


def test_newest_first_within_a_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """The order inside a group is unchanged."""
    monkeypatch.setattr(lr, "MAX_OPEN", 9)
    tasks = [
        branch("bad1"),
        branch("bad3", "2026-01-03"),
        branch("good1"),
        branch("good2", "2026-01-02"),
    ]
    assert lr.candidates(tasks, FRONTIER) == ["bad3", "good2", "bad1", "good1"]


def test_the_verdict_is_asked_for_last() -> None:
    """Asked first, the model decides before it has written down what it found."""
    text = " ".join(review_job.review_spec("abc", "a" * 40, "T", "body", "ok").split())
    assert "`findings` and `probes` first and `verdict` as the last key" in text
