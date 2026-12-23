---
id: lr6a-review-run
kind: feature
risk: R2
priority: 1
steps: 80
minutes: 60
data_class: public
gates: [done:ty1-queue-types, done:lr4c-report-real-tasks, done:lr5-review-model, done:lr5c-review-diff, done:sf1-review-fields, done:lt1-limit-policy]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr6a_review_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_metrics.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6a_review_run.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr6a_review_run.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: run a review and read its verdict

## Goal
Teach scripts/local-coder/task_queue.py to run a task whose `job` is `review`. The verdict is advisory: it never sets `review`, never changes the reviewed task's state, and nothing of a review is checked out, committed, pushed or merged. This file is protected: an independent reviewer reads every line.

1. Add `import local_review` and `import review_job` in the sibling import block, and `"review"` at the end of `JOBS`.
2. `run_agent`: when `task.get("job") == "review"`, append `["--review-model", task["review_model"], "--review-base", task["review_base"]]` to `cmd`. `run.py` writes the diff between the two commits for the reviewer.
3. `share_timeline`: return at once for a review task (a review's timeline is not exported).
4. New `review_attempt(task, q, log, brief) -> Outcome`, next to `attempt`:
   - `sha = task.get("review_sha")`, `model = task.get("review_model")`. When `reviews`, `sha`, `model` or `review_base` is missing, or `data_class` is not `"public"`, raise `AttemptFailed("not a review the queue made", final=True)`: a spec dropped in the inbox cannot start one.
   - `result, output = run_agent(task, sha, log, q)`; a None result raises `AttemptFailed("run.py gave no result: " + output[-200:], infra=True)`.
   - Fill `brief` with the keys the code path in `_run_code_path` fills.
   - Read `patch.diff` in `result["task_dir"]` with `errors="replace"`; on `OSError` raise `AttemptFailed("the review left no patch", infra=True)`. Never open the verdict file itself: it could be a link.
   - `record = local_review.read_review(patch, {"model": model, "sha": sha, "time": now(), "minutes": result.get("minutes")})`.
   - When `record["verdict"] == "none"`, raise `AttemptFailed(f"no usable verdict: {record['error']}", feedback=f"Write {review_job.VERDICT_PATH} exactly in the answer format, then submit.")`.
   - Return `{"ok": True, "branch": None, "note": f"advisory: {record['verdict']}", "local_review": record}`.
   `attempt` returns `review_attempt(...)` first, before its other branches.

Leave `Queue.finish` alone: lr6-review-attempt stores the verdict.

## Tests
Create tests/aiplatform/test_lr6a_review_run.py. Import the module as tests/aiplatform/test_local_queue.py does (its first 40 lines). Never run Docker, git or a model: monkeypatch `task_queue.run_agent` with a fake that writes `patch.diff` into a folder under `tmp_path` and returns `({"task_dir": ..., "minutes": 3, "exit_status": "Submitted"}, "")`. A usable patch comes from `patch` and `_verdict_text` in `tests.aiplatform.test_lr2_read_review`. Build a queue with a review task `rv-a` with `job` "review", `reviews` "a", `review_sha` (40 times "a"), `review_base` (40 times "b"), `review_model` "qwen3.6-27b", `depends_on` []. Call `task_queue.review_attempt(task, q, log, brief)` directly, with `log` a file in `tmp_path` and `brief` a dict.
- A blocking verdict: the outcome has `ok` True, `branch` None, note "advisory: changes", and `local_review` with `blocks` True and the right `sha`; the fake got `review_sha` as the base; `brief` has `minutes` 3.
- A patch without a verdict: `AttemptFailed` whose text starts with "no usable verdict", with feedback.
- `run_agent` returning `(None, "boom")`, and a task folder without patch.diff: `AttemptFailed` with `infra` True.
- `reviews`, `review_sha`, `review_base` or `review_model` missing, and `data_class` "internal": `AttemptFailed` with `final` True, and `run_agent` is never called.
- `task_queue.attempt` sends a review task to `review_attempt` (monkeypatch it).
- The real `run_agent`'s command: monkeypatch what test_local_queue.py's run_agent tests monkeypatch. `--review-model` with the name and `--review-base` with the commit are there for a review and absent for a code task.
- `share_timeline` on a review task does not call `run_export.export_run`; on a code task it does.

## Read only these
- `sed -n '/^sys.path.insert/,/^JOBS/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def run_agent(/,/^def wait_exporting(/p;/^def share_timeline(/,/^def verify(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^class AttemptFailed/,/^def _draft_note(/p;/^def _run_code_path(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def read_review(/,/^    """$/p' scripts/local-coder/local_review.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`
- `grep -n 'run_agent' tests/aiplatform/test_local_queue*.py`
- `sed -n 1,45p tests/aiplatform/test_lr2_read_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
