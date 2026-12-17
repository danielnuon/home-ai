---
id: dj3-run
kind: feature
priority: 50
steps: 90
minutes: 40
data_class: public
depends_on: [dj2-draft-note]
allowed_paths:
  - src/aiplatform/jobs/draft_runner.py
  - tests/aiplatform/test_draft_runner.py
checks:
  - python -m pytest -q tests/aiplatform/test_draft_runner.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/draft_runner.py tests/aiplatform/test_draft_runner.py
  - ruff format --check src/aiplatform/jobs/draft_runner.py tests/aiplatform/test_draft_runner.py
  - mypy src/aiplatform/jobs/draft_runner.py
---
# Draft job runner: write `run`

## Goal
Write the body of `run` in `src/aiplatform/jobs/draft_runner.py` exactly as its docstring
says, then delete the now-unused `_not_written` function and its `NoReturn` import. Append
tests to `tests/aiplatform/test_draft_runner.py` with fake model and writer classes.

## Read only these
- `grep -n "class Model\|class DraftWriter\|def run" -A25 src/aiplatform/jobs/draft_runner.py`
- `sed -n 1,40p tests/aiplatform/test_draft_runner.py` (imports and `_job` helper).

## Rules
- Do not touch other functions, docstrings, signatures or constants (pinned, including
  `check_job`'s source).

## Fakes (write them in the test file)
A `FakeModel` that records `messages` and `max_tokens` and returns a fixed answer (or raises
a given exception); a `FakeWriter` that records `(cls, name, text)` and returns
`"drafts/" + name`.

## Tests to add (about 7)
1. A valid job returns `"drafts/2026-12-17-draft-roof-email-j1.md"`; the writer got class
   INTERNAL, that name, and text equal to `render_draft(job, answer, today)`.
2. The model got `build_messages(job)` and `max_tokens == MAX_ANSWER_TOKENS`.
3. A job refused by `check_job` (kind "code") raises `JobError`; the model and writer were
   never called.
4. A restricted job for an internal persona raises `JobError` and nothing is called.
5. A model error (`RuntimeError`) propagates and the writer is never called.
6. A writer error (`FileExistsError`) propagates.
Run `ruff format` on both files before finishing.
