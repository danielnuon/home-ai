"""Tests that a work item is reviewed once, on its last branch, against all of it."""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan

ITEM = "idea-1"
CHAIN = [f"{ITEM}-{end}" for end in ("1i", "1t", "1c", "note")]
LAST = CHAIN[-1]
SHA, PARENT, FORK = "a" * 40, "b" * 40, "c" * 40


@pytest.fixture
def q(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A queue with one built item while a reviewer model is loaded."""
    queue = tq.Queue(tmp_path / "q")
    folder = queue.root / tq.work_items.FOLDER / ITEM
    folder.mkdir(parents=True)
    tq.work_items.store_answer(folder, "requirements", REQUIREMENTS)
    slices = plan(CODE)
    tq.work_items.store_answer(folder, "plan", {"version": 1, "slices": slices})
    text = (folder / tq.work_items.SHOWN).read_text()
    for task_id, spec in tq.work_plan.slice_specs(ITEM, text, slices):
        queue.add_work(ITEM, task_id, spec)
        finish(queue, task_id)
    monkeypatch.setattr(tq.shim, "loaded_models", lambda: ["qwen3.6-27b"])
    monkeypatch.setattr(tq, "branch_commits", lambda _id, sha: (sha, PARENT))
    monkeypatch.setattr(tq, "item_base", lambda commit: {SHA: FORK}[commit])
    # These tests cover ordinary review planning, not seed scenarios.
    # Patch load_seeds so the queue never tries to read the real catalog,
    # and patch build so it fails if seed planning is accidentally triggered.
    monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: [])
    monkeypatch.setattr(
        tq.seeded_review,
        "build",
        lambda seed, ref, git: pytest.fail("build must not be reached in review planning tests"),
    )
    return queue


def finish(q: Any, task_id: str) -> None:
    """The task's branch passed its checks."""
    fields = {"state": "review", "sha": SHA, "branch": f"local/{task_id}"}
    q.save(q.load(task_id) | fields, "review", "3 checks passed")


def review_ids(q: Any) -> list[str]:
    """The branches that got a review task."""
    return [task["reviews"] for task in q.tasks() if task["job"] == "review"]


def test_only_the_last_branch_is_reviewed(q: Any) -> None:
    """The reviewer gets the whole item and the whole change."""
    tq.plan_reviews(q)
    assert review_ids(q) == [LAST]
    review = q.load(f"rv-{LAST}")
    assert (review["review_sha"], review["review_base"]) == (SHA, FORK)
    text = (q.root / "tasks" / f"rv-{LAST}.md").read_text()
    assert f"# Review {LAST}: Count open notes\n" in text
    for part in ("No count is shown.", "## Slice 1: Count", "def count_open(", FORK):
        assert part in text
    assert PARENT not in text


@pytest.mark.parametrize("task_id", [CHAIN[0], LAST])
def test_an_unfinished_item_is_not_reviewed(q: Any, task_id: str) -> None:
    """While any task still waits, no branch of the item is looked at."""
    q.save(q.load(task_id) | {"state": "pending"}, "queued")
    tq.plan_reviews(q)
    assert review_ids(q) == []


@pytest.mark.parametrize("item", [None, "idea-2", "../work/idea-1", ""])
def test_any_other_task_is_reviewed_by_its_own_spec(q: Any, item: str | None) -> None:
    """Also one that names an item the queue doesn't have."""
    (q.root / "inbox" / "a.md").write_text(
        "---\nid: a\ndata_class: public\n---\n# A task\n\nMade-up body.\n"
    )
    q.ingest()
    finish(q, "a")
    if item is not None:
        q.save(q.load("a") | {"work_item": item}, "made up")
    q.add_review("a", ["qwen3.6-27b"])
    assert q.load("rv-a")["review_base"] == PARENT
    text = (q.root / "tasks" / "rv-a.md").read_text()
    assert "# Review a: A task\n" in text
    assert "Made-up body." in text
    assert "Slice 1" not in text


def test_a_chain_without_a_start_is_tried_once(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The reason is stored, so the item parks instead of asking every minute."""

    def fail(_commit: str) -> str:
        raise ValueError("the branch does not start on main")

    monkeypatch.setattr(tq, "item_base", fail)
    tq.plan_reviews(q)
    record = q.load(LAST)["local_review"]
    assert (record["verdict"], record["sha"]) == ("none", SHA)
    assert record["error"] == "the branch does not start on main"
    assert review_ids(q) == []


@pytest.mark.parametrize(
    ("code", "out", "good"),
    [(0, FORK + "\n", True), (1, FORK, False), (0, "", False), (0, "c" * 39, False)],
)
def test_the_base_is_where_the_chain_left_main(
    monkeypatch: pytest.MonkeyPatch, code: int, out: str, good: bool
) -> None:
    """Anything but one full commit id is refused."""
    asked: list[list[str]] = []

    def fake(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        asked.append(cmd)
        return subprocess.CompletedProcess(cmd, code, stdout=out, stderr="")

    monkeypatch.setattr(tq.subprocess, "run", fake)
    if good:
        assert tq.item_base(SHA) == FORK
    else:
        with pytest.raises(ValueError, match="does not start on main"):
            tq.item_base(SHA)
    repo = ["git", "-C", str(tq.REPO)]
    assert asked == [[*repo, "merge-base", "refs/remotes/origin/main", SHA]]
