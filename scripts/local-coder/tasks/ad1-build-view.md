---
id: ad1-build-view
kind: feature
risk: R1
priority: 6
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/pipeline_engine/build_view.py
  - tests/aiplatform/test_ad1_build_view.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad1_build_view.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/pipeline_engine/build_view.py tests/aiplatform/test_ad1_build_view.py
  - ruff format --check src/aiplatform/pipeline_engine/build_view.py tests/aiplatform/test_ad1_build_view.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/build_view.py
  - pydoclint src/aiplatform/pipeline_engine/build_view.py
---
# Atlas: word the build report

## Goal
In src/aiplatform/pipeline_engine/build_view.py write the bodies of `task_row` and `answer` exactly as their docstrings say. Use small private helpers with docstrings: one that puts text on one line and cuts it, one that cuts a list to MAX_ROWS and says how many are left, one per kind of view. Both bodies are the last stubs: delete `_not_written`, the NoReturn import and the `# noqa` marks that are no longer needed.

## Tests
Create tests/aiplatform/test_ad1_build_view.py:
- `task_row`: a public task keeps its title; `restricted` and `unknown` give "Private job" and an empty why; an id starting with "atlas-" is asked by "Atlas"; a title with newlines and 500 characters comes back on one line with 200; an unknown state stays as it is.
- `overview` with one task in every state: the exact `counts` dict, one running row, `stuck` 1, and only the `wait_owner` request in `needs_owner`. No key holds a private task's title.
- Each list view shows only its states, in the report's order; 15 waiting tasks give 12 rows and `more` 3.
- `item`: a request id gives the request and its "<id>-..." tasks but not those of "<id>x-1"; a task id gives the task; an unknown id gives `found` None and no tasks.
- With `problem` set, `overview` has only as_of, stale, notice and problem; `plan` still has the phases.
- An unknown view and `item` with "" raise ValueError.
- Every answer passes `json.dumps`.

## Read only these
- `cat src/aiplatform/pipeline_engine/build_view.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
