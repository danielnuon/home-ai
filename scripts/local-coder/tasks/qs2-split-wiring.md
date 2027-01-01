---
id: qs2-split-wiring
kind: feature
risk: R2
priority: 5
steps: 25
minutes: 35
data_class: public
depends_on: [qs1b-split-plan]
allowed_paths:
  - scripts/local-coder/work_plan.py
  - scripts/local-coder/work_items.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_qs2_split_walk.py
  - docs/engineering/first-factory-run.md
  - docs/changes/split-stuck-tasks.md
checks:
  - python -m pytest -q tests/aiplatform/test_qs2_split_walk.py tests/aiplatform/test_qs1_split_rules.py tests/aiplatform/test_qs1b_split_plan.py tests/aiplatform/test_work_items.py tests/aiplatform/test_work_plan.py tests/aiplatform/test_wp2_step_items.py tests/aiplatform/test_factory_contracts.py tests/test_docs_frontmatter.py
  - ruff check scripts/local-coder/work_plan.py scripts/local-coder/work_items.py scripts/local-coder/task_queue.py tests/aiplatform/test_qs2_split_walk.py
  - ruff format --check scripts/local-coder/work_plan.py scripts/local-coder/work_items.py scripts/local-coder/task_queue.py tests/aiplatform/test_qs2_split_walk.py
  - mypy --follow-imports=silent scripts/local-coder/work_plan.py scripts/local-coder/work_items.py scripts/local-coder/task_queue.py tests/aiplatform/test_qs2_split_walk.py
---
# Split a stuck task: join it to the queue

## Goal
`split_work.py` decides which stuck slice to split and what the plan becomes. This joins it to the queue. Without the Owner's file `split.enabled` in the queue folder nothing is split.

Everything is finished. Do the three steps exactly, run the checks, and stop.

## Step 1
Run this script once, from the repo's folder:

````python
from pathlib import Path


def swap(name: str, *pairs: tuple[str, str]) -> None:
    path = Path(name)
    text = path.read_text()
    for old, new in pairs:
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    path.write_text(text)


swap(
    "scripts/local-coder/work_plan.py",
    (
        'made += make(f"{item}-{number}", one, context)',
        'made += make(str(one.get("stem") or f"{item}-{number}"), one, context)',
    ),
)
swap(
    "scripts/local-coder/work_items.py",
    ("import work_plan\n\nFOLDER", "import split_work\nimport work_plan\n\nFOLDER"),
    (
        """            action, note = work_plan.decide(facts(folder, by_id, act))
""",
        """            action, note = work_plan.decide(facts(folder, by_id, act))
            if (action, note) == ("park", "a task is stuck"):
                action, note = _split(folder, by_id, add)
""",
    ),
    (
        """def _add_specs(
""",
        '''def _split(
    folder: Path,
    by_id: Mapping[str, Mapping[str, Any]],
    add: Callable[[str, str, str], None],
) -> tuple[str, str]:
    """Let the planner split the slice of a stuck task; an item that can't be split parks."""
    plan = slices(folder)
    found = split_work.stuck(folder.name, plan, by_id)
    if found is None:
        return "park", "a task is stuck"
    switch = folder.parents[1] / split_work.SWITCH
    if switch.is_symlink() or not switch.is_file():
        return "park", "a task is stuck; splitting it is switched off"
    job = by_id.get(f"{found[0]}-split")
    if job is not None and job["state"] in ("blocked", "cancelled"):
        return "park", "a task is stuck and could not be split"
    if job is None:
        shown = read_file(folder / SHOWN) or ""
        task_id, spec = split_work.split_spec(folder.name, plan, *found, shown)
        add(folder.name, task_id, spec)
    return "wait", "splitting a stuck task"


def _add_specs(
''',
    ),
    (
        """*chain(folder, by_id)]
            out +=""",
        """*chain(folder, by_id)]
            ids += [f"{s}-split" for s in split_work.stems(folder.name, slices(folder))]
            out +=""",
    ),
)
swap(
    "scripts/local-coder/task_queue.py",
    ("import spec_size\n", "import spec_size\nimport split_work\n"),
    (
        '"requirements" if task_id.endswith("-req") else "plan"',
        """next(
                (step for end, step in PLAN_STEPS.items() if task_id.endswith(end)), "plan"
            )""",
    ),
    (
        'SPLIT_NOTE = "needs',
        '''PLAN_STEPS = {"-req": "requirements", "-plan": "plan", "-split": "split"}
"""The planner's step, by the ending of its task's id."""
SPLIT_NOTE = "needs''',
    ),
    (
        """        try:
            work_items.store_answer(folder, task["work_step"], answer)
""",
        """        step = "requirements" if task["work_step"] == "requirements" else "plan"
        try:
            work_items.store_answer(folder, step, answer)
""",
    ),
    (
        """    step = task.get("work_step")
    if not task.get("work_item") or step not in ("requirements", "plan"):
""",
        """    step = str(task.get("work_step"))
    if not task.get("work_item") or step not in PLAN_STEPS.values():
""",
    ),
    (
        """        answer = read_plan(step, patch, result["base"])
""",
        """        if step == "split":
            answer = read_plan("plan", patch, result["base"])
            folder = q.root / work_items.FOLDER / task["work_item"]
            stem = task["id"].removesuffix("-split")
            plan = work_items.slices(folder)
            # A retried task may have passed while the split waited; its work must stand.
            found = split_work.stuck(folder.name, plan, _by_id(q))
            if found is None or found[0] != stem:
                raise AttemptFailed("the task is not stuck any more; nothing to split", final=True)
            answer["slices"] = split_work.joined(folder.name, plan, stem, answer["slices"])
        else:
            answer = read_plan(step, patch, result["base"])
""",
    ),
    (
        """        passed: set[str] = set()
        try:
            by_id = _by_id(q)""",
        """        for folder in work_items.items(q.root):
            for old, new in split_work.replaced(folder.name, work_items.slices(folder), _by_id(q)):
                q.supersede(old, [new])
        passed: set[str] = set()
        try:
            by_id = _by_id(q)""",
    ),
)
swap(
    "docs/engineering/first-factory-run.md",
    (
        """- A task that fails twice parks its whole job. The step that splits or repairs a failed task by
  itself (`repair_path.py`, stage H0) has no caller yet.
""",
        """- A task that fails twice parks its whole job. The planner can split its part in two instead, at
  most twice, once the file `split.enabled` is in the queue folder. Leave it out of this trial:
  only made-up answers have tested it. Repairing a broken spec by itself is not built.
""",
    ),
)
````

## Step 2
Create `tests/aiplatform/test_qs2_split_walk.py` with exactly this text:

````python
"""A stuck task is split and its item goes on, in a real queue folder without a model or git."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform import test_wp2_step_items as steps
from tests.aiplatform.test_work_plan import CODE, DOCS, plan

tq, wi = steps.tq, steps.wi
q = steps.q
HALVES = [CODE, {**CODE, "test_file": "tests/aiplatform/test_count_half.py"}]
FAIL = {"ok": False, "infra": False, "final": False, "note": "check failed: pytest"}


def fail(q: Any, task_id: str) -> None:
    """Two failed tries, recorded by the queue itself."""
    for _ in range(2):
        q.finish(q.claim(q.load(task_id)), dict(FAIL))
    assert q.load(task_id)["state"] == "blocked"


def start(q: Any) -> None:
    """An approved item with two slices, whose first code task failed for good."""
    steps.built(q)
    folder = q.root / wi.FOLDER / steps.ITEM
    wi.store_answer(folder, "plan", {"version": 1, "slices": plan(CODE, DOCS)})
    tq.step_items(q)
    steps.put(q, "idea-1-note", state="pending", depends_on=["idea-1-2"])
    steps.put(q, "idea-1-1c", state="pending")
    fail(q, "idea-1-1c")


def split(q: Any, stem: str, answer: list[dict[str, Any]], monkeypatch: Any) -> Any:
    """Run the planner's task with a made-up answer, as the queue would."""
    task = q.claim(q.load(f"{stem}-split"))
    folder = q.root / "made-up"
    folder.mkdir(exist_ok=True)
    (folder / "patch.diff").write_text("made up")
    monkeypatch.setattr(tq, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(
        tq, "run_agent", lambda *_a: ({"task_dir": str(folder), "base": "a" * 40}, "")
    )
    monkeypatch.setattr(tq, "read_plan", lambda *_a: {"version": 1, "slices": list(answer)})
    q.finish(task, tq.execute(task, "origin/main", q))
    return q.load(f"{stem}-split")


def states(q: Any) -> dict[str, str]:
    """Every task's state."""
    return {t["id"]: t["state"] for t in q.tasks()}


def test_without_the_switch_it_parks(q: Any) -> None:
    """Off until the Owner's file is there; a link is not the file."""
    start(q)
    tq.step_items(q)
    assert steps.shown(q) == ("parked", "a task is stuck; splitting it is switched off")
    (q.root / "other").write_text("")
    (q.root / "split.enabled").symlink_to(q.root / "other")
    tq.step_items(q)
    assert steps.shown(q)[0] == "parked"
    assert "idea-1-1-split" not in steps.ids(q)


def test_a_split_replaces_the_slice_and_the_item_goes_on(
    q: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The halves start from main, and what came after the slice waits for the second half."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    assert steps.shown(q) == ("building", "splitting a stuck task")
    job = q.load("idea-1-1-split")
    assert (job["job"], job["work_step"], job["work_item"]) == ("plan", "split", "idea-1")
    count = len(q.tasks())
    tq.step_items(q)
    assert len(q.tasks()) == count
    assert split(q, "idea-1-1", HALVES, monkeypatch)["state"] == "done"
    tq.step_items(q)
    tq.step_items(q)
    now = states(q)
    assert {now[f"idea-1-1{e}"] for e in "itc"} == {"superseded"}
    assert q.load("idea-1-1c")["replaced_by"] == ["idea-1-1x2c"]
    assert [t["id"] for t in q.eligible()] == ["idea-1-1x1i"]
    assert q.load("idea-1-1x1i")["depends_on"] == []
    assert q.load("idea-1-1x2i")["depends_on"] == ["idea-1-1x1c"]
    by_id = {t["id"]: t for t in q.tasks()}
    assert tq.resolved_deps(q.load("idea-1-2"), by_id) == ["idea-1-1x2c"]
    folder = q.root / wi.FOLDER / steps.ITEM
    assert wi.chain(folder, by_id)[-2:] == ["idea-1-2", "idea-1-note"]
    for task_id in wi.chain(folder, by_id):
        steps.put(q, task_id, state="review", branch=f"local/{task_id}")
    assert q.base_for(q.load("idea-1-2")) == "refs/heads/local/idea-1-1x2c"
    tq.step_items(q)
    assert steps.shown(q) == ("review", "built; waits for a review")


def test_a_refused_answer_is_tried_again_and_then_parks(
    q: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The plan stays as it was, and the reason goes to the planner and not to Brain."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    plan_file = q.root / wi.FOLDER / steps.ITEM / wi.PLAN
    before = plan_file.read_text()
    first = split(q, "idea-1-1", [CODE, CODE], monkeypatch)
    assert first["state"] == "pending"
    assert first["note"] == "the planner's answer was refused"
    assert "same test file" in json.dumps(first["history"])
    for _ in range(2):
        last = split(q, "idea-1-1", [CODE], monkeypatch)
    assert last["state"] == "blocked"
    assert plan_file.read_text() == before
    tq.step_items(q)
    assert steps.shown(q) == ("parked", "a task is stuck and could not be split")


@pytest.mark.parametrize("next_one", ["waiting", "blocked"])
def test_a_late_split_leaves_finished_work_alone(
    q: Any, monkeypatch: pytest.MonkeyPatch, next_one: str
) -> None:
    """The task was retried and passed while its split waited, whatever came after it."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    plan_file = q.root / wi.FOLDER / steps.ITEM / wi.PLAN
    before = plan_file.read_text()
    for end in "itc":
        steps.put(q, f"idea-1-1{end}", state="review", branch=f"local/idea-1-1{end}")
    if next_one == "blocked":
        fail(q, "idea-1-2")
    late = split(q, "idea-1-1", HALVES, monkeypatch)
    assert late["state"] == "blocked"
    assert late["note"] == "the task is not stuck any more; nothing to split"
    assert plan_file.read_text() == before
    tq.step_items(q)
    now = states(q)
    assert {now[f"idea-1-1{end}"] for end in "itc"} == {"review"}
    assert not [task_id for task_id in now if "x1" in task_id or "x2" in task_id]


def test_a_split_of_a_half_and_then_no_more(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second failure splits a half; the third parks the item."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    split(q, "idea-1-1", HALVES, monkeypatch)
    for _ in range(2):
        tq.step_items(q)
    steps.put(q, "idea-1-1x1i", state="review")
    fail(q, "idea-1-1x1t")
    tq.step_items(q)
    again = [{**CODE, "test_file": f"tests/aiplatform/test_{n}.py"} for n in "ab"]
    assert split(q, "idea-1-1x1", again, monkeypatch)["state"] == "done"
    for _ in range(2):
        tq.step_items(q)
    assert [t["id"] for t in q.eligible()] == ["idea-1-1x1x1i"]
    by_id = {t["id"]: t for t in q.tasks()}
    assert tq.resolved_deps(q.load("idea-1-1x2i"), by_id) == ["idea-1-1x1x2c"]
    assert tq.resolved_deps(q.load("idea-1-2"), by_id) == ["idea-1-1x2c"]
    fail(q, "idea-1-1x1x1i")
    tq.step_items(q)
    assert steps.shown(q) == ("parked", "a task is stuck")


def test_cancelling_the_item_stops_the_split(q: Any) -> None:
    """The planner's waiting task goes with the rest."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    (q.root / wi.FOLDER / steps.ITEM / wi.CANCELLED).write_text("{}")
    tq.step_items(q)
    assert states(q)["idea-1-1-split"] == "cancelled"


def test_only_the_queue_makes_a_split_task(tmp_path: Path) -> None:
    """A spec from the inbox with such an id has no work item and is refused."""
    queue = tq.Queue(tmp_path / "q")
    outcome = tq.execute({"id": "x-1-split", "attempts": 1, "job": "plan"}, "origin/main", queue)
    assert outcome["final"] is True
````

## Step 3
Create `docs/changes/split-stuck-tasks.md` with exactly this text:

````markdown
# The factory can split a task that failed for good

When a task of a request fails for good, the planner can split its part into two smaller ones, and
the work goes on from there. At most two splits for each planned part; then the request waits for
the Owner, as today. Off until the file `split.enabled` is in the queue folder.
````

## Boundaries
Only the listed paths. Change nothing else in them, and no docstring, signature or constant that is there: a contract test pins them. Fix nothing you come across.

## Done when
All checks pass.

Note: `scripts/local-coder/split_work.py` its tests are already on your base branch (from qs1-split-rules and qs1b-split-plan). Don't create or change them.
