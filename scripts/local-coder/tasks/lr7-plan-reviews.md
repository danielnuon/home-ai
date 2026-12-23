---
id: lr7-plan-reviews
kind: feature
risk: R2
priority: 7
steps: 90
minutes: 60
data_class: public
depends_on: [lr6-review-attempt]
gates: [done:su1b-drain-restart, done:sl1-short-lane, done:wk1-worker-number]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7_plan_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_queue_sampling_clock.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: plan advisory reviews while a reviewer model is loaded

## Goal
Make scripts/local-coder/task_queue.py create a review task `rv-<id>` for finished code tasks, but only while a reviewer model is loaded. With none loaded, which is the case today, it does nothing. This file is protected: an independent reviewer reads every line.

1. `REVIEW_CHECK_S = 60`, with a docstring: seconds between checks for branches to review.
2. `branch_commits(task_id: str) -> tuple[str, str]`: the commit of `refs/heads/local/<task_id>` in `REPO` and its parent (`<ref>^`), each from `git -C <REPO> rev-parse --verify -q <ref>^{commit}` with `subprocess.run(..., capture_output=True, text=True, check=False, timeout=60)`. A non-zero exit, or output that is not 40 lowercase hex characters, raises `ValueError("the branch is not in the mini's repo")`. Every queue branch is exactly one commit on its base, so the parent is the base.
3. `Queue.add_review(self, task_id: str, loaded: list[str]) -> None`:
   - `model = local_review.pick_reviewer(loaded, local_review.coder_of(task))`; return when None.
   - Inside one `try`: get the two commits; when the task has a `sha` and it is not the branch's commit, raise `ValueError("the branch is not at the recorded commit")`; read `tasks/<id>.md`, drop its front matter, and build `review_job.review_spec(task_id, base, task["title"], body, task["note"])`; `front = parse_front(spec)`.
   - On `(OSError, ValueError, subprocess.SubprocessError)`: store `local_review.read_review("", meta)` on the task as `local_review`, with `error` set to the first 200 characters of the error, save it with the event `local_review`, and return. `meta` has `model`, `time` (`now()`) and `sha`: the task's own `sha`, or the branch's commit when the task has none. This stops the same task being tried every minute.
   - Otherwise write the spec to `tasks/<review id>.md` and create the record directly, not through the inbox: `new_task(rid, front, self._maybe_load(rid))`, then set `title=f"Review {task_id}"`, `depends_on=[]` (the reviewed task may merge meanwhile), `reviews=task_id`, `review_sha=<commit>`, `review_model=model`, and save it with the event `queued`.
4. `plan_reviews(q: Queue) -> None`: `loaded = shim.loaded_models()`; return unless a name in `local_review.REVIEWERS` is loaded. Read `q.root / local_review.FRONTIER_FILE` (missing counts as empty, `errors="replace"`), parse it, and call `add_review` for every id `local_review.candidates(q.tasks(), frontier)` returns. Wrap the whole body in `try/except Exception` that only logs (`# noqa: BLE001`, reviews are advisory and never stop the queue).
5. `supervise`: a keyword-only argument `planner: Callable[[Queue], None] | None = None`. After `collect(q, running)` and before `q.eligible()`, when `planner` is set and the queue is not draining, call it at most every `REVIEW_CHECK_S` seconds, the first time at once. Without a planner, do not call `time.monotonic` an extra time: test_queue_sampling_clock.py counts the calls. `main` passes `planner=plan_reviews`.
6. `export_view`: leave review tasks out of `tasks`, `counts` and `events`, and leave out every event named `local_review`. Brain shows nothing new. Never export `local_review`, `reviews`, `review_sha` or `review_model`.

## Tests
Create tests/aiplatform/test_lr7_plan_reviews.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines). Never run git, Docker or a model: monkeypatch `task_queue.branch_commits`, `task_queue.shim.loaded_models` and, for `branch_commits` itself, `subprocess.run`. Build a queue with task `a` from an inbox spec with body text, then set `state` "review", `branch` "local/a" and `sha`.
- A loaded reviewer: `rv-a` is `pending` with `job` "review", `data_class` "public", `depends_on` [], `reviews`, `review_sha`, `review_model`; its spec file holds the body text and the base commit; `a` is unchanged; `rv-a` is in `q.eligible()`.
- Only the coder's model loaded, or an empty list: no `rv-a`, and `branch_commits` is never called.
- A second call changes nothing while `rv-a` is pending, done or cancelled. After `a` gets a new `sha`, a done `rv-a` is queued again with `attempts` 0.
- `branch_commits` raising `ValueError`, raising `subprocess.TimeoutExpired`, or giving a commit other than the task's `sha`: `a` gets `local_review` with `verdict` "none", no `rv-a` exists, and `local_review.candidates` no longer returns `a`.
- `loaded_models` raising: `plan_reviews` logs and returns.
- `branch_commits`: both commits returned; exit 1 and short output raise.
- `supervise` with a planner that records calls: called on the first pass, not again before 60 seconds (fake clock as in test_queue_sampling_clock.py). A task the planner adds is run before `supervise` returns.
- `export_view` as JSON text holds none of `rv-a`, `local_review`, `review_sha` or a finding's text, and its counts leave out `rv-a`.

## Read only these
- `sed -n '/^def new_task(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/    def store_local_review(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def export_view(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise(/,$p' scripts/local-coder/task_queue.py`
- `sed -n '/^def candidates(/,/^def verdict_text(/p' scripts/local-coder/local_review.py`
- `sed -n '/^def review_spec(/,/    """$/p' scripts/local-coder/review_job.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`
- `cat tests/aiplatform/test_queue_sampling_clock.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
