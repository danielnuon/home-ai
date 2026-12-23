---
id: lr7-plan-reviews
kind: feature
risk: R2
priority: 1
steps: 80
minutes: 60
data_class: public
depends_on: [lr7b-hide-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7_plan_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_queue_sampling_clock.py tests/aiplatform/test_su1b_drain_restart.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: plan advisory reviews while a reviewer model is loaded

## Goal
Make scripts/local-coder/task_queue.py create review tasks by itself, but only while a reviewer model is loaded. With none loaded, which is the case today, it does nothing. `Queue.add_review` already makes one review task. This file is protected: an independent reviewer reads every line.

1. `REVIEW_CHECK_S = 60`, with a docstring: seconds between checks for branches to review.
2. `plan_reviews(q: Queue) -> None`: `loaded = shim.loaded_models()`; return unless a name in `local_review.REVIEWERS` is loaded. Read `q.root / local_review.FRONTIER_FILE` (missing counts as empty, `errors="replace"`), parse it, and call `add_review` for every id `local_review.candidates(q.tasks(), frontier)` returns. Wrap the whole body in `try/except Exception` that only logs (`# noqa: BLE001`, reviews are advisory and never stop the queue).
3. `supervise`: a keyword-only argument `planner: Callable[[Queue], None] | None = None`. After `collect(q, running)` and before `q.eligible()`, when `planner` is set and the queue is not draining, call it at most every `REVIEW_CHECK_S` seconds, the first time at once. Without a planner, do not call `time.monotonic` an extra time: test_queue_sampling_clock.py counts the calls. `main` passes `planner=plan_reviews`.

Keep `supervise` flat: put the timing into a small helper, as `_poll_update` does.

## Tests
Create tests/aiplatform/test_lr7_plan_reviews.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines). Never run git, Docker or a model. Monkeypatch `task_queue.branch_commits` and `task_queue.shim.loaded_models`. Build a queue with task `a` from an inbox spec with body text, then set `state` "review", `branch` "local/a" and `sha`.
- A loaded reviewer: `plan_reviews(q)` makes `rv-a`. Only the coder's model loaded, or an empty list: no `rv-a`.
- A second call changes nothing while `rv-a` is pending, done or cancelled. After `a` gets a new `sha`, a done `rv-a` is queued again with `attempts` 0.
- `loaded_models` raising: `plan_reviews` logs and returns.
- `supervise` with a planner that records its calls: called on the first pass, not again before 60 seconds (fake clock as in test_queue_sampling_clock.py). A task the planner adds is run before `supervise` returns.
- `supervise` with an update waiting (`update_check` returns a commit): the planner is not called any more.

## Read only these
- `sed -n '/    def add_review(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise(/,/^def queue_code_update(/p;/^def _poll_update(/,$p' scripts/local-coder/task_queue.py`
- `sed -n '/^def candidates(/,/^    """$/p;/^def frontier_records(/,/^    """$/p' scripts/local-coder/local_review.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`
- `cat tests/aiplatform/test_queue_sampling_clock.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
