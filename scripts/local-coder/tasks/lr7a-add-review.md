---
id: lr7a-add-review
kind: feature
risk: R2
priority: 1
steps: 80
minutes: 60
data_class: public
depends_on: [lr6-review-attempt]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7a_add_review.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7a_add_review.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7a_add_review.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7a_add_review.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: make the review task for one branch

## Goal
Give scripts/local-coder/task_queue.py what it needs to create a review task `rv-<id>` for a finished code task. Nothing calls it yet. This file is protected: an independent reviewer reads every line.

1. `branch_commits(task_id: str) -> tuple[str, str]`: the commit of `refs/heads/local/<task_id>` in `REPO` and its parent (`<ref>^`), each from `git -C <REPO> rev-parse --verify -q <ref>^{commit}` with `subprocess.run(..., capture_output=True, text=True, check=False, timeout=60)`. A non-zero exit, or output that is not 40 lowercase hex characters, raises `ValueError("the branch is not in the mini's repo")`. Every queue branch is exactly one commit on its base, so the parent is the base.
2. `Queue.add_review(self, task_id: str, loaded: list[str]) -> None`:
   - `model = local_review.pick_reviewer(loaded, local_review.coder_of(task))`; return when None.
   - Inside one `try`: get the two commits; when the task has a `sha` and it is not the branch's commit, raise `ValueError("the branch is not at the recorded commit")`; read `tasks/<id>.md`, drop its front matter, and build `review_job.review_spec(task_id, base, task["title"], body, task["note"])`; `front = parse_front(spec)`.
   - On `(OSError, ValueError, subprocess.SubprocessError)`: store `local_review.read_review("", meta)` on the task as `local_review`, with `error` set to the first 200 characters of the error, save it with the event `local_review`, and return. `meta` has `model`, `time` (`now()`) and `sha`: the task's own `sha`, or the branch's commit when the task has none. This stops the same task being tried every minute.
   - Otherwise write the spec to `tasks/<review id>.md` and create the record directly, not through the inbox: `new_task(rid, front, self._maybe_load(rid))`, then set `title=f"Review {task_id}"`, `depends_on=[]` (the reviewed task may merge meanwhile), `reviews=task_id`, `review_sha=<commit>`, `review_base=<base>`, `review_model=model`, and save it with the event `queued`.

## Tests
Create tests/aiplatform/test_lr7a_add_review.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines). Never run git, Docker or a model. Monkeypatch `task_queue.branch_commits` and, for `branch_commits` itself, `subprocess.run`. Build a queue with task `a` from an inbox spec with body text, then set `state` "review", `branch` "local/a" and `sha`. Call `q.add_review("a", ["qwen3.6-27b"])`.
- `rv-a` is `pending` with `job` "review", `data_class` "public", `depends_on` [], `reviews`, `review_sha`, `review_base` (the parent commit) and `review_model`; its spec file holds the body text and the base commit; `a` is unchanged; `rv-a` is in `q.eligible()`.
- `loaded` holding only another model: no `rv-a`, and `branch_commits` is never called.
- `branch_commits` raising `ValueError`, raising `subprocess.TimeoutExpired`, or giving a commit other than the task's `sha`: `a` gets `local_review` with `verdict` "none" and an `error`, no `rv-a` exists, and `local_review.candidates(q.tasks(), {})` no longer returns `a`.
- `branch_commits`: both commits returned; exit 1 and short output raise.

## Read only these
- `sed -n '/^def new_task(/,/^def /p;/^def parse_front(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/    def store_local_review(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def pick_reviewer(/,/^def candidates(/p' scripts/local-coder/local_review.py`
- `sed -n '/^def review_spec(/,/    """$/p' scripts/local-coder/review_job.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
