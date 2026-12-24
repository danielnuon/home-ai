---
id: wp3-item-reviews
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [wp2-step-items]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp3_item_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp3_item_reviews.py tests/aiplatform/test_wp2_step_items.py tests/aiplatform/test_lr7a_add_review.py tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp3_item_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp3_item_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: review a work item once, on its last branch

## Goal
The tasks of a work item form a chain of branches, and the last one holds them all. In scripts/local-coder/task_queue.py, review only that one, against the whole item, from where the chain left `main`. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """            text = (self.root / "tasks" / f"{task_id}.md").read_text()
"""
new = """            base, title, text = self._review_subject(task, commit, base)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """review_job.review_spec(task_id, base, task["title"], body, task["note"])"""
new = """review_job.review_spec(task_id, base, title, body, task["note"])"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def write_status(self) -> None:
"""
new = """    def _review_subject(self, task: Task, commit: str, parent: str) -> tuple[str, str, str]:
        \"\"\"The base, title and text to review a branch against: its spec, or its whole item.\"\"\"
        folder = self.root / work_items.FOLDER / str(task.get("work_item"))
        if folder not in work_items.items(self.root):
            return parent, task["title"], (self.root / "tasks" / f"{task['id']}.md").read_text()
        brief = work_items.review_brief(folder)  # The item's last branch holds all of it.
        return item_base(commit), spec_title(brief, task["id"]), brief

    def write_status(self) -> None:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def risk_of(spec: str) -> str:
"""
new = """def item_base(commit: str) -> str:
    \"\"\"Where a work item's chain of branches left ``main``, in the mini's own repo.

    Args:
        commit: The commit of the item's last branch.

    Returns:
        The commit on ``main``.

    Raises:
        ValueError: Git gave no full commit id.
    \"\"\"
    cmd = ["git", "-C", str(REPO), "merge-base", "refs/remotes/origin/main", commit]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    if done.returncode or not re.fullmatch(r"[0-9a-f]{40}", done.stdout.strip()):
        raise ValueError("the branch does not start on main")
    return done.stdout.strip()


def risk_of(spec: str) -> str:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    \"\"\"Add advisory reviews of finished branches while a reviewer model is loaded.

    Reviews never stop the queue: any fault is logged.
"""
new = """    \"\"\"Add advisory reviews of finished branches while a reviewer model is loaded.

    A work item is reviewed once, on its last branch. Reviews never stop the queue: any fault is
    logged.
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        for task_id in local_review.candidates(q.tasks(), _frontier(q)):
"""
new = """        by_id = _by_id(q)
        inner = work_items.not_reviewed_alone(q.root, by_id)
        alone = [task for task_id, task in by_id.items() if task_id not in inner]
        for task_id in local_review.candidates(alone, _frontier(q)):
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_wp3_item_reviews.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp3_item_reviews.py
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
```

## Read only these
- `sed -n '/^def plan_reviews(/,/^def plan_work(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
