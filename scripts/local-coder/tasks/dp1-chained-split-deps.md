---
id: dp1-chained-split-deps
kind: feature
risk: R2
priority: 2
steps: 60
minutes: 45
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_dp1_chained_split_deps.py
checks:
  - python -m pytest -q tests/aiplatform/test_dp1_chained_split_deps.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_dp1_chained_split_deps.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_dp1_chained_split_deps.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: a task may wait on a chain of split tasks

## Goal
A task `c` depends on `old`. `old` was split into `a` and `b`, and `b` depends on `a`. When `a` and `b` are both in review, `c` waits with "more than one dependency awaits review; merge one first". But the branch of `b` was built on `a`, so it already holds both, and `c` can start from it. In scripts/local-coder/task_queue.py:

1. Add below `replaced_closure`:
   `def review_tips(deps: list[str], by_id: dict[str, Task]) -> list[str]:` with a docstring with Args and Returns. `waiting` is the ids of `deps` whose state is "review". Return those that no other id in `waiting` leads to: `[d for d in waiting if not any(d in reachable(o, by_id) for o in waiting if o != d)]`. When two lead to each other the result is empty: return `waiting` then, so the task keeps waiting.
2. `Queue.waiting_reason`: replace the `in_review` line and its test with `if len(review_tips(deps, by_id)) > 1:`. The text stays the same.
3. `Queue.base_for`: with `tips = review_tips(resolved_deps(task, by_id), by_id)`, return `refs/heads/<branch>` of the first of `tips` that has a branch, otherwise "origin/main".

Change nothing else. This file is protected: an independent reviewer reads every line.

## Tests
Create tests/aiplatform/test_dp1_chained_split_deps.py. Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines). Build tasks with `task_queue.new_task(id, {"depends_on": [...], "data_class": "public"}, None)`, set `state`, `branch` ("local/<id>") and `replaced_by`, and save them with `q.save`.
- `old` superseded by `a` and `b`, both in review, `b` depending on `a`, and `c` depending on `old`: `waiting_reason` is None and `base_for` gives "refs/heads/local/b". The same with `replaced_by` in the order b, a.
- `b` was split again into `d`, which depends on `a`: the base is "refs/heads/local/d".
- `a` and `b` in review without a link between them: the text "more than one dependency awaits review; merge one first".
- `a` done and `b` in review: the base is "refs/heads/local/b". Both done: "origin/main".
- Three in review, `b` on `a`, and `e` alone: still "more than one dependency awaits review; merge one first".
- `a` and `b` in review that depend on each other: `review_tips` returns both, and `c` keeps waiting.
- One dependency in review: as before, its own branch.

## Read only these
- `sed -n '/    def waiting_reason/,/    def gate_open/p;/    def base_for/,/    def claim/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def reachable/,/^def known/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def new_task/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
