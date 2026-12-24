---
id: wp1-plan-attempt
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [wp1a-read-plan]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp1_plan_attempt.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp1_plan_attempt.py tests/aiplatform/test_wp1a_read_plan.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1_plan_attempt.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1_plan_attempt.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: run a planner task and store what it wrote

## Goal
Teach scripts/local-coder/task_queue.py to run a task whose `job` is `plan`. Only the queue sets its fields `work_item` and `work_step`. Its answer is one JSON file, read from the patch, checked by `read_plan` and stored in the item's folder. Nothing is committed or pushed. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """import verify_gates
import work_plan
"""
new = """import verify_gates
import work_items
import work_plan
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """"summarize", "review")
"""
new = """"summarize", "review", "plan")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """findings stay out of the history
"""
new = """findings stay out of the history
        self._store_answer(task, outcome)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """self._finish_review(task, outcome, record):
            return
"""
new = """self._finish_review(task, outcome, record):
            return
        if task.get("job") == "plan" and outcome.get("ok"):  # there is no branch to review
            task.update(state="done", note=outcome["note"])
            self.save(task, "done", task["note"])
            return
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def store_local_review(self,"""
new = """    def _store_answer(self, task: Task, outcome: Outcome) -> None:
        \"\"\"Put a planner's checked answer into its item; the history keeps only the note.\"\"\"
        answer = outcome.pop("answer", None)
        if answer is None:
            return
        folder = self.root / work_items.FOLDER / task["work_item"]
        try:
            work_items.store_answer(folder, task["work_step"], answer)
        except OSError:
            outcome.update(ok=False, infra=True, note="the planner's answer could not be stored")

    def store_local_review(self,"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def attempt(task: Task, base: str, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
"""
new = """def plan_attempt(task: Task, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
    \"\"\"Run a planner task and check the one file it wrote. Nothing is committed or pushed.

    Args:
        task: The planner task, made by the queue: ``work_item`` and ``work_step`` say for what.
        q: The queue.
        log: The attempt's log file.
        brief: Gets the run's numbers, also when the attempt fails.

    Returns:
        The outcome, with what the planner wrote as ``answer``.

    Raises:
        AttemptFailed: The queue did not make this task, the run failed, or its answer was
            refused. The reason of a refusal is only in ``feedback``, because Brain shows notes.
    \"\"\"
    step = task.get("work_step")
    if not task.get("work_item") or step not in ("requirements", "plan"):
        raise AttemptFailed("not a planner task the queue made", final=True)
    fetch = ["git", "-C", str(REPO), "fetch", "-q", "origin",
             "+refs/heads/main:refs/remotes/origin/main"]  # fmt: skip
    if sh(fetch, log, timeout=180):
        raise AttemptFailed("git fetch of main failed", infra=True)
    result, output = run_agent(task, "origin/main", log, q)
    if result is None:
        raise AttemptFailed("run.py gave no result: " + output[-200:], infra=True)
    keys = ("exit_status", "steps", "minutes", "task_dir", "model", "usage", "sandbox")
    brief.update({k: result.get(k) for k in keys})
    try:
        patch = (Path(result["task_dir"]) / "patch.diff").read_text(errors="replace")
    except OSError:
        raise AttemptFailed("the planner left no patch", infra=True) from None
    try:
        answer = read_plan(step, patch, result["base"])
    except ValueError as err:
        advice = f"Your file was refused: {err}. Fix that, check it, and submit again."
        raise AttemptFailed("the planner's answer was refused", feedback=advice) from None
    return {"ok": True, "branch": None, "note": f"{step} written", "answer": answer}


def attempt(task: Task, base: str, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        return review_attempt(task, q, log, brief)
"""
new = """        return review_attempt(task, q, log, brief)
    if task.get("job") == "plan":
        return plan_attempt(task, q, log, brief)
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
Create tests/aiplatform/test_wp1_plan_attempt.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp1_plan_attempt.py
"""Tests for running a planner task and storing what it wrote."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

RULES = "config/factory/protected_paths.txt"
BASE = "a" * 40
GOOD = patch(tq.work_plan.REQUIREMENTS_FILE, json.dumps(REQUIREMENTS))
PLAN = patch(tq.work_plan.PLAN_FILE, json.dumps({"version": 1, "slices": [CODE]}))


class Bench:
    """A queue with one item, and a stand-in for the planner's run."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Make the queue; nothing here starts git or a program."""
        self.q = tq.Queue(tmp_path / "q")
        self.item = self.q.root / "work" / "idea-1"
        self.item.mkdir(parents=True)
        self.run_folder = tmp_path / "run"
        self.run_folder.mkdir()
        self.patch: str | None = GOOD
        self.reply: Any = {"task_dir": str(self.run_folder), "base": BASE, "exit_status": "X"}
        self.files = {RULES: "config/", "src/aiplatform/vault/notes.py": "text"}
        self.fetch_result = 0
        self.runs: list[str] = []
        monkeypatch.setattr(tq, "run_agent", self.run)
        monkeypatch.setattr(tq, "sh", self.fetch)
        monkeypatch.setattr(tq, "_base_file", self.base_file)
        monkeypatch.setattr(tq, "publish", lambda *_: pytest.fail("a planner task was pushed"))

    def fetch(self, cmd: list[str], _log: Path, timeout: int) -> int:
        """Only ``main`` is fetched, and only with a time limit."""
        assert cmd[:2] == ["git", "-C"]
        assert cmd[3:] == ["fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"]
        assert timeout == 180
        return self.fetch_result

    def base_file(self, base: str, path: str) -> str | None:
        """A file of the commit the planner started from."""
        assert base == BASE
        return self.files.get(path)

    def run(self, _task: Any, base: str, _log: Path, _q: Any) -> tuple[Any, str]:
        """Leave the patch where run.py leaves it."""
        self.runs.append(base)
        if self.patch is not None:
            (self.run_folder / "patch.diff").write_text(self.patch)
        return self.reply, "x" * 300 + "the end"

    def add(self, step: str = "requirements", **changes: Any) -> None:
        """Queue the planner task the way the queue does."""
        text = "---\nid: idea-1-ask\njob: plan\ndata_class: internal\n---\n# Ask\n\nBody.\n"
        (self.q.root / "inbox" / "idea-1-ask.md").write_text(text)
        self.q.ingest()
        task = self.q.load("idea-1-ask") | {"work_item": "idea-1", "work_step": step} | changes
        self.q.save(task, "queued")

    def go(self) -> dict[str, Any]:
        """One attempt, from claim to finish; returns the task afterwards."""
        task = self.q.claim(self.q.load("idea-1-ask"))
        self.q.finish(task, tq.execute(task, "unused", self.q))
        found: dict[str, Any] = self.q.load("idea-1-ask")
        return found

    def stored(self) -> list[str]:
        """The files in the item's folder."""
        return sorted(path.name for path in self.item.iterdir())


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    """A queue with an empty item."""
    return Bench(tmp_path, monkeypatch)


def test_good_requirements_are_stored(bench: Bench) -> None:
    """The task is done without a branch, and the answer is only in the item's folder."""
    bench.add()
    task = bench.go()
    assert (task["state"], task["note"]) == ("done", "requirements written")
    assert task.get("branch") is None
    assert bench.runs == ["origin/main"]
    events = (bench.q.root / "events.jsonl").read_text().splitlines()
    assert json.loads(events[-1])["event"] == "done"
    assert (bench.item / "requirements.md").read_text().startswith("# Count open notes")
    assert json.loads((bench.item / "requirements.json").read_text()) == REQUIREMENTS
    assert "answer" not in task["history"][-1]
    assert "Count open notes" not in (bench.q.root / "tasks" / "idea-1-ask.json").read_text()


def test_a_good_plan_is_stored(bench: Bench) -> None:
    """A plan has its own file."""
    bench.patch = PLAN
    bench.add("plan")
    assert bench.go()["note"] == "plan written"
    assert bench.stored() == ["plan.json"]
    assert len(json.loads((bench.item / "plan.json").read_text())["slices"]) == 1


def test_a_refused_answer_is_tried_again_with_the_reason(bench: Bench) -> None:
    """The reason reaches the planner's next attempt and never a note."""
    bench.patch = patch(tq.work_plan.REQUIREMENTS_FILE, json.dumps(REQUIREMENTS | {"extra": 1}))
    bench.add()
    task = bench.go()
    assert (task["state"], task["note"]) == ("pending", "the planner's answer was refused")
    assert bench.stored() == []
    advice = tq.attempt_spec(task, bench.q).read_text()
    assert "Your file was refused: " in advice
    assert "needs exactly the keys" in advice


def test_a_plan_for_a_protected_file(bench: Bench) -> None:
    """Nothing is stored for a plan the rules refuse."""
    bench.patch = PLAN
    bench.files[RULES] = "src/aiplatform/vault/"
    bench.add("plan")
    assert bench.go()["note"] == "the planner's answer was refused"
    assert bench.stored() == []


def no_list(bench: Bench) -> None:
    """The base has no protected list."""
    bench.patch = PLAN
    del bench.files[RULES]


def no_result(bench: Bench) -> None:
    """run.py ended without a result."""
    bench.reply = None


def no_patch(bench: Bench) -> None:
    """The run left no patch."""
    bench.patch = None


def no_fetch(bench: Bench) -> None:
    """GitHub can't be reached."""
    bench.fetch_result = 1


def no_folder(bench: Bench) -> None:
    """The item's folder is gone, so the answer has no place."""
    bench.item.rmdir()
    bench.patch = PLAN


@pytest.mark.parametrize(
    ("fault", "note"),
    [
        (no_list, "protected list missing on the base"),
        (no_result, "run.py gave no result: " + "x" * 193 + "the end"),
        (no_patch, "the planner left no patch"),
        (no_fetch, "git fetch of main failed"),
        (no_folder, "the planner's answer could not be stored"),
    ],
)
def test_trouble_outside_the_task(bench: Bench, fault: Any, note: str) -> None:
    """The task waits and tries again, and no attempt is counted."""
    bench.add("plan")
    fault(bench)
    task = bench.go()
    assert (task["state"], task["note"], task["attempts"]) == ("pending", note, 0)
    assert task["infra_failures"] == 1
    assert not (bench.item / "plan.json").exists()


@pytest.mark.parametrize(
    "changes", [{"work_item": None}, {"work_step": None}, {"work_step": "code"}]
)
def test_only_the_queue_starts_a_planner(bench: Bench, changes: dict[str, Any]) -> None:
    """A spec from the inbox can't: it blocks at once and nothing runs."""
    bench.add(**changes)
    task = bench.go()
    assert (task["state"], task["note"]) == ("blocked", "not a planner task the queue made")
    assert bench.runs == []


def test_the_front_matter_cannot_name_an_item(bench: Bench) -> None:
    """``work_item`` in a spec's front matter is not taken over."""
    text = (
        "---\nid: idea-1-ask\njob: plan\ndata_class: internal\n"
        "work_item: idea-1\nwork_step: plan\n---\n# Ask\n\nBody.\n"
    )
    (bench.q.root / "inbox" / "idea-1-ask.md").write_text(text)
    bench.q.ingest()
    assert bench.go()["state"] == "blocked"
    assert bench.runs == []


def test_the_numbers_of_a_run_are_kept(bench: Bench) -> None:
    """A planner's attempt is measured like any other."""
    numbers = {"steps": 4, "minutes": 2.5, "model": "m", "usage": {"calls": 1}, "sandbox": {}}
    bench.reply |= numbers
    bench.add()
    entry = bench.go()["history"][-1]
    assert numbers | {"exit_status": "X"} == {key: entry[key] for key in [*numbers, "exit_status"]}
    assert entry["task_dir"] == str(bench.run_folder)
```

## Read only these
- `sed -n '/^def review_attempt(/,/^def execute(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
