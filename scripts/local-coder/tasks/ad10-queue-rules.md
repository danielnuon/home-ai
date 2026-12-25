---
id: ad10-queue-rules
kind: feature
risk: R2
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad9b-pick, wp4-export-items]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_ad10_queue_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad10_queue_rules.py tests/aiplatform/test_wp2_step_items.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ad10_queue_rules.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ad10_queue_rules.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: apply the rules for Atlas's work

## Goal
Connect directed.py to scripts/local-coder/task_queue.py. Save this as a file in /tmp and run it from /work with `python3`; it stops with an error when an old text is not found exactly once:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
pairs = [
    ("import diffcheck\n", "import diffcheck\nimport directed\n"),
    (
        """        task["worker"] = worker
        self.save(task, "claimed", f"attempt {task['attempts']}")
""",
        """        task["worker"] = worker
        by_id = {t["id"]: t for t in self.tasks()}
        by_id[task["id"]] = {**task, "from_atlas": False}  # a new branch is judged anew
        task["from_atlas"] = directed.directed(task["id"], by_id)
        self.save(task, "claimed", f"attempt {task['attempts']}")
""",
    ),
    (
        """                to_claim = drain_fill(
                    ready,
""",
        """                to_claim = drain_fill(
                    [t for t in ready if not directed.directed(t["id"], by_id)],
""",
    ),
    (
        """                to_claim = choose(ready, running_tasks, workers - len(running))
""",
        """                free = workers - len(running)
                to_claim = directed.pick(ready, running_tasks, free, workers, by_id, choose)
""",
    ),
    (
        """            running_tasks = [q.load(i) for i in running]
""",
        """            running_tasks = [q.load(i) for i in running]
            by_id = _by_id(q) if ready else {}
""",
    ),
    (
        """        for task_id in work_items.advance(q.root, _by_id(q), act, now(), q.add_work):
            task = q.load(task_id)
""",
        """        for task_id in work_items.advance(q.root, _by_id(q), act, now(), q.add_work):
            task = q.load(task_id)
            if directed.missing_check(task, _by_id(q), _frontier(q)):
                continue  # Atlas's work: a local review alone never lets it merge.
""",
    ),
    (
        """        what = f"review branch `{t['branch']}`" if t["state"] == "review" else t["note"]
""",
        """        what = f"review branch `{t['branch']}`" if t["state"] == "review" else t["note"]
        if t["state"] == "review" and directed.directed(t["id"], by_id):
            what += " (asked for through Atlas: it can't merge without your verdict)"
""",
    ),
]
for old, new in pairs:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```
If a line is too long for ruff, run `ruff format` on the file.

## Tests
Create tests/aiplatform/test_ad10_queue_rules.py:
Load task_queue as tests/aiplatform/test_wp2_step_items.py does and copy its fixture for a queue with one item whose id is ITEM; use the item id "atlas-1".
- With the switch file `reviews.enabled` and a local review that approves the last branch, `step_items` does not set `review`. After a line with verdict as_is, reviewer "claude" and the branch's sha in `frontier-reviews.jsonl`, it sets "approve". With reviewer "codex" too; with another sha not.
- The same item under the id "idea-1" is approved without any frontier line, as before.
- `Queue.claim` notes `from_atlas`: True for a task whose dependency "atlas-1-1c" is in review, False once that one is done, also when the task was noted True on an earlier attempt. A task noted True stays directed in review after "atlas-1-1c" is done.
- `supervise` with 4 workers and a runner that records what it starts: with six other ready tasks and two directed ones, never more than one directed task runs at once, and one starts before the others are finished.
- `render_status` names the reason on the line of a directed branch in review and not on another one.

## Read only these
- `sed -n '/    def claim/,/        return task/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def step_items/,/^def _step/p;/^def supervise/,/^def queue_code_update/p;/^def render_status/,/## All tasks/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def directed/,$p' scripts/local-coder/directed.py`
- `sed -n 1,75p tests/aiplatform/test_wp2_step_items.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
