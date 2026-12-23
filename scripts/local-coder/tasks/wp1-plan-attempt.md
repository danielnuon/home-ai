---
id: wp1-plan-attempt
kind: feature
risk: R2
priority: 4
steps: 90
minutes: 60
data_class: public
gates: [done:lr6-review-attempt, done:vg3-verify-wiring]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp1_plan_attempt.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp1_plan_attempt.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1_plan_attempt.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1_plan_attempt.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: run a planner task and store what it wrote

## Goal
Teach scripts/local-coder/task_queue.py to run a task whose `job` is `plan`. Such a task has the fields `work_item` (an item id) and `work_step` (`"requirements"` or `"plan"`), which only the queue sets. Its answer is one JSON file, read from the patch, checked by `work_plan`, and stored in `queue/work/<item>/`. Nothing it does is committed or pushed.

1. Add `import diffcheck`, `import work_items` and `import work_plan` to the sibling imports, and `"plan"` at the end of `JOBS`.
2. `_clear(text: str) -> bool`: whether the scrubber finds nothing. Inside the function, add `str(HERE.parents[1] / "src")` to `sys.path` when it is missing, `from aiplatform.inference import scrubber`, and return `scrubber.scan(text).clear`.
3. `read_plan(step: str, patch: str, base: str) -> dict[str, Any]`:
   - `"requirements"`: `work_plan.parse_requirements(work_plan.created_text(patch, work_plan.REQUIREMENTS_FILE), _clear)`.
   - `"plan"`: `protected = _base_file(base, "config/factory/protected_paths.txt")`; None raises `AttemptFailed("protected list missing on the base", infra=True)`. Return `{"version": 1, "slices": work_plan.parse_plan(work_plan.created_text(patch, work_plan.PLAN_FILE), diffcheck.load_patterns(protected), lambda path: _base_file(base, path) is not None)}`.
4. `plan_attempt(task, q, log, brief) -> Outcome`, next to `review_attempt`:
   - `step = task.get("work_step")`. When `work_item` is missing or `step` is not one of the two, raise `AttemptFailed("not a planner task the queue made", final=True)`: a spec dropped in the inbox cannot start one.
   - `result, output = run_agent(task, "origin/main", log, q)`; a None result raises `AttemptFailed("run.py gave no result: " + output[-200:], infra=True)`. Fill `brief` with the keys `review_attempt` fills.
   - Read `patch.diff` in `result["task_dir"]` with `errors="replace"`; on `OSError` raise `AttemptFailed("the planner left no patch", infra=True)`. Never open the planner's own files.
   - `answer = read_plan(step, patch, result["base"])`. On `ValueError as err` raise `AttemptFailed("the planner's answer was refused", feedback=f"Your file was refused: {err}. Fix that, check it, and submit again.") from None`. The reason goes only in `feedback`: notes are shown in Brain.
   - Return `{"ok": True, "branch": None, "note": f"{step} written", "answer": answer}`.
   `attempt` returns `plan_attempt(...)` for `job` "plan" before its code path.
5. `Queue.finish`: `answer = outcome.pop("answer", None)` next to the line that pops `local_review`, so it is not copied into the history. For a successful plan task: `work_items.store_answer(self.root / work_items.FOLDER / task["work_item"], task["work_step"], answer)`, then `state="done"` and the note, save with the event `done`, return. It never enters `review`. A failed plan task follows the normal path (retry, then `blocked`).

## Tests
Create tests/aiplatform/test_wp1_plan_attempt.py. Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines) and `from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, patch`. Monkeypatch `task_queue.run_agent` with a fake that writes `patch.diff` under `tmp_path` and returns `({"task_dir": ..., "base": "a" * 40, "exit_status": "Submitted"}, "")`, and `task_queue._base_file`. Make a queue, the folder `work/idea-1`, and a task `idea-1-req` with `job` "plan", `work_item` "idea-1", `work_step` "requirements", saved with `q.save`. Run `q.claim`, `task_queue.execute`, `q.finish`.
- Good requirements: the task is `done` without a branch, `work/idea-1/requirements.md` starts with "# Count open notes", and the history holds no `answer`.
- An unknown key in the JSON: `pending` again; the note is exactly "the planner's answer was refused"; the retry's spec (as `attempt_spec` builds it) holds "needs exactly the keys".
- Requirements whose title is "Mail person@corp.test": refused (the real `_clear`).
- A good plan (`_base_file` returns "config/" for the protected list and text for `src/aiplatform/vault/notes.py`, None otherwise): `plan.json` is stored with one slice. With "src/aiplatform/vault/" as the protected list: refused, no `plan.json`.
- The protected list missing: an infra failure, no `plan.json`.
- `job: plan` from the inbox: `blocked` after one attempt and `run_agent` never called.
- No test's `task_queue.publish` is ever called (monkeypatch it to raise).

## Read only these
- `sed -n '/^def _base_file(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def review_attempt(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def finish(/,/    def store_local_review(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def store_answer/,/^def next_specs/p' scripts/local-coder/work_items.py`
- `sed -n 1,75p tests/aiplatform/test_work_plan.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no Docker, no git, no model, no new packages, only made-up values.

## Done when
All checks pass.
