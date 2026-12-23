---
id: se5-store-seed-result
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 50
data_class: public
gates: [done:se4-seed-commits, done:lr7-plan-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_se5_store_seed_result.py
checks:
  - python -m pytest -q tests/aiplatform/test_se5_store_seed_result.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_lr6_review_attempt.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_se5_store_seed_result.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_se5_store_seed_result.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: keep what a seeded review caught

## Goal
A seeded review is an ordinary review task that also has `seed`, `seed_day`, `seed_path` and `seed_lines`. When it finishes, write one line to `seeded_review.RESULTS_FILE` instead of storing a verdict on a reviewed task. Nothing makes such a task yet. This file is protected: an independent reviewer reads every line.

1. Add `import seeded_review` to the sibling imports of scripts/local-coder/task_queue.py.
2. `Queue._store_seed_result(self, task, record) -> None`, next to `store_local_review`: append `seeded_review.result_line(task["seed_day"], task["seed"], record, task["seed_path"], task["seed_lines"])` to `self.root / seeded_review.RESULTS_FILE` as UTF-8, with one `write` call.
3. `Queue.store_local_review`: when the task has a `seed`, call `_store_seed_result` and return before anything else.

A review that gives up without an infra failure already calls `store_local_review` with the verdict "none", so it counts as a miss. An infra failure stores nothing. Leave both as they are.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Tests
Create tests/aiplatform/test_se5_store_seed_result.py. Import the module and build the queue as tests/aiplatform/test_lr6_review_attempt.py does, with its fake `run_agent`. Never run Docker, git or a model. The review task is `rv-daily-20260102-1`, `reviews` "daily-20260102-1", with `seed` "a", `seed_day` "2026-01-02", `seed_path` "src/a.py" and `seed_lines` [10].
- A blocking finding on "src/a.py" line 10: the task is `done`, the file has one line with `caught` true, and `seeded_review.parse_results` reads it without problems.
- An approval: `caught` false. No other task's record changes.
- A patch without a verdict until the tries run out: one line, verdict "none", `caught` false, and the task is `cancelled`.
- `run_agent` returning `(None, "")` until the interrupt cap: no file.
- A second result is added after the first.
- A review task without `seed` still stores `local_review` on the reviewed task, and no results file appears.
- A spec dropped in the inbox with `seed: a` in its front matter makes a task record without `seed`.

## Read only these
- `sed -n '/    def store_local_review(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^sys.path.insert/,/^JOBS/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def result_line/,/^    """$/p' scripts/local-coder/seeded_review.py`
- `sed -n 1,80p tests/aiplatform/test_lr6_review_attempt.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
