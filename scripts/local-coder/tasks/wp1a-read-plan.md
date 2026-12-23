---
id: wp1a-read-plan
kind: feature
risk: R2
priority: 3
steps: 60
minutes: 45
data_class: public
gates: [done:lr6-review-attempt, done:vg3-verify-wiring]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp1a_read_plan.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp1a_read_plan.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1a_read_plan.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1a_read_plan.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: check what a planner task wrote

## Goal
In scripts/local-coder/task_queue.py, add the two functions that read a planner's answer out of its patch and check it. `work_plan` holds the rules. Nothing calls them yet. This file is protected: an independent reviewer reads every line.

1. Add `import diffcheck` (when it is missing) and `import work_plan` to the sibling imports.
2. `_clear(text: str) -> bool`: whether the scrubber finds nothing. Inside the function, add `str(HERE.parents[1] / "src")` to `sys.path` when it is missing, `from aiplatform.inference import scrubber`, and return `scrubber.scan(text).clear`.
3. `read_plan(step: str, patch: str, base: str) -> dict[str, Any]`:
   - `"requirements"`: `work_plan.parse_requirements(work_plan.created_text(patch, work_plan.REQUIREMENTS_FILE), _clear)`.
   - `"plan"`: `protected = _base_file(base, "config/factory/protected_paths.txt")`; None raises `AttemptFailed("protected list missing on the base", infra=True)`. Return `{"version": 1, "slices": work_plan.parse_plan(work_plan.created_text(patch, work_plan.PLAN_FILE), diffcheck.load_patterns(protected), lambda path: _base_file(base, path) is not None)}`.

## Tests
Create tests/aiplatform/test_wp1a_read_plan.py. Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines) and `from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, patch`. Monkeypatch `task_queue._base_file`. Build patches with `patch`, the way test_work_plan.py does.
- Good requirements give the same dict as the JSON.
- An unknown key: `ValueError` with "needs exactly the keys".
- Requirements whose title is "Mail person@corp.test": `ValueError` (the real `_clear`).
- A good plan (`_base_file` returns "config/" for the protected list, text for `src/aiplatform/vault/notes.py`, None otherwise): `version` 1 and one slice. With "src/aiplatform/vault/" as the protected list: `ValueError`.
- The protected list missing: `AttemptFailed` with `infra` True.

## Read only these
- `sed -n '/^sys.path.insert/,/^JOBS/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def _base_file(/,/^def /p;/^class AttemptFailed/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def created_text/,/^    """$/p;/^def parse_requirements/,/^    """$/p;/^def parse_plan/,/^    """$/p' scripts/local-coder/work_plan.py`
- `sed -n 1,75p tests/aiplatform/test_work_plan.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
