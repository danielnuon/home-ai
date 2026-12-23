"""Tests for non-code task review (branch=None) in the local task queue."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = f"---\nid: {task_id}\ndata_class: public\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def set_state(q: Any, task_id: str, state: str, **fields: Any) -> None:
    """Set a task's state and any other fields, and save it."""
    task = q.load(task_id)
    task.update(state=state, **fields)
    q.save(task, "test")


def test_draft_in_review_blocks_dependent(tmp_path: Path) -> None:
    """A code task depending on a draft in review waits; reason mentions the dep and review."""
    q = make(tmp_path, a="class: draft\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch=None, note="draft public/x.md")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("b"), by_id)
    assert "a" in reason
    assert "review" in reason


def test_draft_in_done_allows_dependent(tmp_path: Path) -> None:
    """A code task depending on a draft in done is eligible; base is origin/main."""
    q = make(tmp_path, a="class: draft\n", b="depends_on: [a]\n")
    set_state(q, "a", "done", branch=None, note="draft public/x.md")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("b"), by_id)
    assert reason is None
    assert q.base_for(q.load("b")) == "origin/main"


def test_triage_in_review_blocks_dependent(tmp_path: Path) -> None:
    """A code task depending on a triage task in review waits."""
    q = make(tmp_path, a="class: triage\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch=None, note="draft internal/y.md")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("b"), by_id)
    assert "a" in reason
    assert "review" in reason


def test_summarize_in_review_blocks_dependent(tmp_path: Path) -> None:
    """A code task depending on a summarize task in review waits."""
    q = make(tmp_path, a="class: summarize\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch=None, note="draft public/z.md")
    by_id = {t["id"]: t for t in q.tasks()}
    reason = q.waiting_reason(q.load("b"), by_id)
    assert "a" in reason
    assert "review" in reason


def test_base_for_skips_non_code_review(tmp_path: Path) -> None:
    """base_for does not construct refs/heads/None for a non-code task in review."""
    q = make(tmp_path, a="class: draft\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch=None, note="draft public/x.md")
    assert q.base_for(q.load("b")) == "origin/main"


def test_code_review_still_provides_branch(tmp_path: Path) -> None:
    """A code task in review with a branch still provides refs/heads/<branch>."""
    q = make(tmp_path, a="class: code\n", b="depends_on: [a]\n")
    set_state(q, "a", "review", branch="local/a")
    assert q.base_for(q.load("b")) == "refs/heads/local/a"


def test_code_review_done_provides_origin_main(tmp_path: Path) -> None:
    """A code task in done provides origin/main as base."""
    q = make(tmp_path, a="class: code\n", b="depends_on: [a]\n")
    set_state(q, "a", "done", branch="local/a")
    assert q.base_for(q.load("b")) == "origin/main"


def test_mixed_deps_code_review_and_draft_review(tmp_path: Path) -> None:
    """When one dep is code-in-review and another is draft-in-review, base is the code branch."""
    q = make(tmp_path, a="class: code\n", c="class: draft\n", b="depends_on: [a, c]\n")
    set_state(q, "a", "review", branch="local/a")
    set_state(q, "c", "review", branch=None, note="draft public/x.md")
    # base_for should pick the code dep's branch, not None
    assert q.base_for(q.load("b")) == "refs/heads/local/a"


def test_eligible_skips_draft_review_dep(tmp_path: Path) -> None:
    """A pending task with a draft-in-review dependency is not eligible."""
    q = make(tmp_path, a="class: draft\n", b="depends_on: [a]\npriority: 10\n")
    set_state(q, "a", "review", branch=None, note="draft public/x.md")
    eligible = q.eligible()
    ids = [t["id"] for t in eligible]
    assert "b" not in ids


def test_eligible_after_draft_done(tmp_path: Path) -> None:
    """A pending task becomes eligible once its draft dependency is done."""
    q = make(tmp_path, a="class: draft\n", b="depends_on: [a]\npriority: 10\n")
    set_state(q, "a", "review", branch=None, note="draft public/x.md")
    eligible = q.eligible()
    assert not any(t["id"] == "b" for t in eligible)
    set_state(q, "a", "done", branch=None, note="draft public/x.md")
    eligible = q.eligible()
    assert any(t["id"] == "b" for t in eligible)
