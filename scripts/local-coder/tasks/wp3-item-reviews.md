---
id: wp3-item-reviews
kind: feature
risk: R2
priority: 3
steps: 80
minutes: 50
data_class: public
depends_on: [wp2-step-items]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp3_item_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp3_item_reviews.py tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp3_item_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp3_item_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: review a work item once, on its last branch

## Goal
The tasks of a work item form a chain of branches, and the last branch holds all of them. Make the review step of scripts/local-coder/task_queue.py review only that last branch, against the whole item, from where the item left `main`.

1. `plan_reviews`: compute `inner = work_items.not_reviewed_alone(q.root, by_id)` with `by_id` from the task list, and give `local_review.candidates` only the tasks whose id is not in `inner`.
2. `item_base(commit: str) -> str`: the output of `git -C <REPO> merge-base refs/remotes/origin/main <commit>`, run the way `branch_commits` runs git. A non-zero exit, or output that is not 40 lowercase hex characters, raises `ValueError("the branch does not start on main")`.
3. `Queue.add_review`: when the task has a `work_item` and the folder `self.root / work_items.FOLDER / <work_item>` is in `work_items.items(self.root)`, then inside the existing `try` the base is `item_base(<commit>)` in place of the parent commit, in the spec and in `review_base`; the body is `work_items.review_brief(folder)` in place of the task's own spec, and the title is the item's first requirements line without "# ". Everything else stays, and other tasks behave as before.

## Tests
Create tests/aiplatform/test_wp3_item_reviews.py. Import the queue as tests/aiplatform/test_lr7a_add_review.py does and reuse how it fakes `branch_commits` and `shim.loaded_models`. Build an item as tests/aiplatform/test_wp2_step_items.py does, with every task in `review` with a `branch` and a `sha`.
- Only the last task gets a review task. Its spec holds "## Slice 1: Count", the requirements and the fake merge base, not the parent commit, and its `review_base` is the fake merge base.
- While one task of the item is pending: no review task for any of them.
- A task outside an item is still reviewed from its parent commit with its own spec.
- `item_base` raising: the last task gets a `local_review` with `verdict` "none", and no review task is made.
- `item_base` itself, with `subprocess.run` monkeypatched: the commit, exit 1, short output.

## Read only these
- `sed -n '/^def branch_commits(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/    def add_review(/,/^    def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def plan_reviews(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def not_reviewed_alone/,/^def to_cancel/p' scripts/local-coder/work_items.py`
- `sed -n 1,80p tests/aiplatform/test_lr7a_add_review.py`
- `sed -n 1,70p tests/aiplatform/test_wp2_step_items.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no Docker, no git, no model, no new packages, only made-up values.

## Done when
All checks pass.
