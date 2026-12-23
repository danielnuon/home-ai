---
id: lr6-review-attempt
kind: feature
risk: R2
priority: 1
steps: 80
minutes: 60
data_class: public
depends_on: [lr6a-review-run]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr6_review_attempt.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr6_review_attempt.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_lt1_limit_policy.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6_review_attempt.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6_review_attempt.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: store a review's verdict on the reviewed task

## Goal
`review_attempt` in scripts/local-coder/task_queue.py returns its record in the outcome as `local_review`. Store it on the reviewed task. It is advisory: it never sets `review` and never changes the reviewed task's state. This file is protected: an independent reviewer reads every line.

1. `Queue.store_local_review(self, task, record) -> None`, after `finish`: load the task named in `reviews` with `_maybe_load`. Store `record` as its `local_review` and save it with the event `local_review`, only when it exists, its state is neither `pending` nor `running`, and its `sha` (when it has one) equals `review_sha`. Otherwise `self.log(...)` that the review was dropped. Change no other field.
2. `Queue._finish_review(self, task, outcome, record) -> bool`, next to it. It returns whether it settled the task:
   - `outcome["ok"]`: `self.store_local_review(task, record)`, `state="done"` and the outcome's note, save with the event `done`, return True. A review never enters the `review` state.
   - Not ok, tries left (`attempts` below `max_attempts`) and either `infra` or an `exit_status` other than "TimeExceeded": return False, so the normal retry runs.
   - Otherwise it gives up. Unless the failure was `infra`, store `local_review.read_review("", {"model": task.get("review_model"), "sha": task.get("review_sha"), "time": now()})` with `error` replaced by the first 200 characters of the outcome's note. Then `state="cancelled"` and the note, save with the event `cancelled`, return True. A review is never `blocked` and never gets a bonus attempt, so it never asks for attention.
3. `Queue.finish`: right after `_write_metrics`, `record = outcome.pop("local_review", None)`, so findings are not copied into the history. For `job` "review": call `_finish_review` before the `ok` branch when the outcome is ok, and otherwise right after `out_of_tries` is computed, which is before `_limit_block`. Return when it gives True.

## Tests
Create tests/aiplatform/test_lr6_review_attempt.py. Import the module as tests/aiplatform/test_local_queue.py does (its first 40 lines). Never run Docker, git or a model: monkeypatch `task_queue.run_agent` with a fake that writes `patch.diff` into a folder under `tmp_path` and returns `({"task_dir": ..., "minutes": 3, "exit_status": "Submitted"}, "")`. A usable patch comes from `patch` and `_verdict_text` in `tests.aiplatform.test_lr2_read_review`. Build a queue with task `a` (state `review`, `branch` "local/a", `sha` 40 times "a") and a review task `rv-a` with `job` "review", `reviews` "a", `review_sha` (40 times "a"), `review_base` (40 times "b"), `review_model` "qwen3.6-27b", `depends_on` []. Run an attempt with `q.claim`, `task_queue.execute(task, "origin/main", q)` and `q.finish`.
- A blocking verdict: `a` keeps state `review`, has no `review` key, and its `local_review` has `blocks` True and the right `sha`; `rv-a` is `done`, has no branch, and its history holds no `local_review`.
- A patch without a verdict on every attempt: the first failure leaves `rv-a` `pending` and `a` without a record; the last leaves it `cancelled`, and `a` gets `verdict` "none" with an `error`.
- An outcome with `exit_status` "TimeExceeded", and one with "LimitsExceeded" on the last attempt: `cancelled`, never `blocked`, and `max_attempts` is unchanged; "TimeExceeded" with `infra` True goes back to `pending` (call `q.finish` with a made-up outcome).
- `run_agent` returning `(None, "")` until the interrupt cap: `rv-a` ends `cancelled` and `a` has no `local_review`.
- `a` got a new `sha` meanwhile, or is `pending`, or is gone: nothing is stored, and `rv-a` is `done`.
- A code task still goes to `review` on success and to `blocked` when it is out of tries.

## Read only these
- `sed -n '/    def _limit_block(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def review_attempt(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def read_review(/,/^    """$/p' scripts/local-coder/local_review.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`
- `sed -n '/^def patch/,/^def _meta/p' tests/aiplatform/test_lr2_read_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
