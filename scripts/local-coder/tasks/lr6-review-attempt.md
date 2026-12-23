---
id: lr6-review-attempt
kind: feature
risk: R2
priority: 7
steps: 90
minutes: 60
data_class: public
gates: [done:ty1-queue-types, done:lr4-report, done:lr5-review-model, done:sf1-review-fields, done:lt1-limit-policy, done:xp2-export-redaction]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr6_review_attempt.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr6_review_attempt.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_self_help.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6_review_attempt.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6_review_attempt.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: run an advisory review and store its verdict

## Goal
Teach scripts/local-coder/task_queue.py to run a task whose `job` is `review` and to store its verdict on the reviewed task as `local_review`. The verdict is advisory: it never sets `review`, never changes the reviewed task's state, and nothing of a review is checked out, committed, pushed or merged. This file is protected: an independent reviewer reads every line.

1. Add `import local_review` and `import review_job` in the sibling import block, and `"review"` at the end of `JOBS`.
2. `run_agent`: when `task.get("job") == "review"`, append `["--review-model", task["review_model"]]` to `cmd`.
3. `share_timeline`: return at once for a review task (a review's timeline is not exported).
4. New `review_attempt(task, q, log, brief) -> Outcome`, next to `attempt`:
   - `sha = task.get("review_sha")`, `model = task.get("review_model")`. When `reviews`, `sha` or `model` is missing, or `data_class` is not `"public"`, raise `AttemptFailed("not a review the queue made", final=True)`: a spec dropped in the inbox cannot start one.
   - `result, output = run_agent(task, sha, log, q)`; a None result raises `AttemptFailed("run.py gave no result: " + output[-200:], infra=True)`.
   - Fill `brief` with the keys the code path in `_run_code_path` fills.
   - Read `patch.diff` in `result["task_dir"]` with `errors="replace"`; on `OSError` raise `AttemptFailed("the review left no patch", infra=True)`. Never open the verdict file itself: it could be a link.
   - `record = local_review.read_review(patch, {"model": model, "sha": sha, "time": now(), "minutes": result.get("minutes")})`.
   - When `record["verdict"] == "none"`, raise `AttemptFailed(f"no usable verdict: {record['error']}", feedback=f"Write {review_job.VERDICT_PATH} exactly in the answer format, then submit.")`.
   - Return `{"ok": True, "branch": None, "note": f"advisory: {record['verdict']}", "local_review": record}`.
   `attempt` returns `review_attempt(...)` first, before its other branches.
5. `Queue.finish`:
   - Right after `_write_metrics`, `record = outcome.pop("local_review", None)`, so findings are not copied into the review task's history.
   - A successful review: `self.store_local_review(task, record)`, set `state="done"` and the note, save with the event `done`, return. It never enters the `review` state.
   - A review that is out of tries: unless the failure was `infra`, store `local_review.read_review("", {"model": task.get("review_model"), "sha": task.get("review_sha"), "time": now()})` with `error` replaced by the first 200 characters of the note. Then set `state="cancelled"`, save with the event `cancelled`, return. It never becomes `blocked`, so it never asks for attention.
6. `Queue.store_local_review(self, task, record) -> None`: load the task named in `reviews` with `_maybe_load`. Store `record` as its `local_review` and save it with the event `local_review`, only when it exists, its state is neither `pending` nor `running`, and its `sha` (when it has one) equals `review_sha`. Otherwise `self.log(...)` that the review was dropped. Change no other field.

## Tests
Create tests/aiplatform/test_lr6_review_attempt.py. Import the module as tests/aiplatform/test_local_queue.py does (its first 40 lines). Never run Docker, git or a model: monkeypatch `task_queue.run_agent` with a fake that writes `patch.diff` into a folder under `tmp_path` and returns `({"task_dir": ..., "minutes": 3, "exit_status": "Submitted"}, "")`. Build a queue with task `a` (state `review`, `branch` "local/a", `sha` 40 times "a") and a review task `rv-a` with `job` "review", `reviews` "a", `review_sha`, `review_model` "qwen3.6-27b", `depends_on` []. Run an attempt with `q.claim`, `task_queue.execute(task, "origin/main", q)` and `q.finish`.
- A blocking verdict: `a` keeps state `review`, has no `review` key, and `local_review` has `blocks` True and the right `sha`; `rv-a` is `done`, has no branch, and its history holds no `local_review`; the fake got `review_sha` as the base.
- An unreadable verdict on every attempt: `rv-a` ends `cancelled` and `a` gets `verdict` "none" with an `error`. The first failure retries and has feedback.
- `run_agent` returning None until the interrupt cap: `rv-a` ends `cancelled` and `a` has no `local_review`.
- `a` got a new `sha` meanwhile, or is `pending`: nothing is stored on it.
- A review spec from the inbox with no `reviews`: `cancelled` after one attempt, `run_agent` never called.
- A review task with `data_class` "internal": `run_agent` never called.
- `run_agent`'s command: monkeypatch what test_local_queue.py's run_agent tests monkeypatch; `--review-model` is there for a review and absent for a code task.
- `share_timeline` on a review task does not call `run_export.export_run`.

## Read only these
- `sed -n '/^sys.path.insert/,/^JOBS/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def finish(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def run_agent(/,/^def wait_exporting(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def share_timeline(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def _run_code_path(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def read_review(/,/^def frontier_records(/p' scripts/local-coder/local_review.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
