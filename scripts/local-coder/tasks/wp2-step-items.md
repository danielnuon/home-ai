---
id: wp2-step-items
kind: feature
risk: R2
priority: 3
steps: 90
minutes: 70
data_class: public
depends_on: [wp2a-add-work]
gates: [done:lr7-plan-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp2_step_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp2_step_items.py tests/aiplatform/test_wp2a_add_work.py tests/aiplatform/test_queue_sampling_clock.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2_step_items.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2_step_items.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: move work items forward between tasks

## Goal
Make scripts/local-coder/task_queue.py take each work item in `queue/work/` one step further while it runs. `work_items` holds all rules; this task only calls it.

1. `DECIDE = "reviews.enabled"` (docstring: while this file exists in the queue folder, a local review may approve or send back a work item; the Owner makes it).
2. `step_items(q: Queue) -> None`:
   - `by_id` from `q.tasks()`. For each id of `work_items.merged_with(q.root, merged_ids(q.root), by_id)`: load it, set `state="done"`, save with the event `done` and the note "merged by the integrator".
   - Reload `by_id`. For each id of `work_items.to_cancel(q.root, by_id)`: load it, remove `review` with `pop`, set `state="cancelled"`, save with the event `cancelled`.
   - Reload `by_id`. `act` is whether `q.root / DECIDE` is a regular file and not a link. For each id `work_items.advance(q.root, by_id, act, now(), q.add_work)` returns: load it; when its `risk` is "R0" or "R1" and `review` is not already "approve", set `review="approve"` and save with the event `approved`.
   - Wrap the whole body in `try/except Exception` that only logs the exception's type (`# noqa: BLE001`, one item must not stop the queue; the message could hold the request's words).
3. `plan_work(q)`: `step_items(q)`, then `plan_reviews(q)`. `main` passes `planner=plan_work` in place of `plan_reviews`.

`Queue.add_work` and `merged_ids` are there already. This file is protected: an independent reviewer reads every line.

## Tests
Create tests/aiplatform/test_wp2_step_items.py. Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines) and `from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan`. Use a real `Queue` in `tmp_path`; answer planner tasks by calling `work_items.store_answer` and setting the task `done`.
- A `request.md` gives a pending task `<item>-req` with `data_class` "internal", `work_item` and `work_step`; a second step adds nothing.
- The whole way: requirements, `approved.json` with the digest from `work_items.view`, plan, then the tasks `-1i`, `-1t`, `-1c`, `-note`, each `depends_on` the one before.
- All in `review` with `sha` "a"*40 and an approving `local_review` (`verdict` "approve", `blocks` False, same `sha`, `findings` []) on the last: no `review` without the `reviews.enabled` file, or when it is a link; "approve" on the last only when it is a file.
- `risk` "R2" on that task: never approved.
- A ledger with the last id in `merges` and `reverted` False: every task of the item is `done` and `state.json` says merged. With `reverted` True: nothing changes.
- `cancelled.json` cancels pending and review tasks and removes `review`; a running task is untouched.
- `work_items.advance` raising `RuntimeError("secret words")`: `step_items` returns and the log has "RuntimeError" but not "secret words".

## Read only these
- `sed -n '/    def add_work(/,/^    def /p;/^def merged_ids(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def plan_reviews(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def main(/,$p' scripts/local-coder/task_queue.py`
- `sed -n '/^def advance/,/^def not_reviewed_alone/p;/^def to_cancel/,/^def /p;/^def merged_with/,/^def /p' scripts/local-coder/work_items.py`
- `sed -n 1,75p tests/aiplatform/test_work_plan.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
