---
id: jr1-job-entry
kind: feature
priority: 40
steps: 160
minutes: 60
data_class: public
allowed_paths:
  - src/aiplatform/jobs/__main__.py
  - tests/aiplatform/test_jobs_entry.py
checks:
  - python -m pytest -q tests/aiplatform/test_jobs_entry.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs tests/aiplatform/test_jobs_entry.py
  - mypy src/aiplatform/jobs
  - "! grep -n 'jr1-job-entry' src/aiplatform/jobs/__main__.py"
---
# Non-code jobs: write parse_spec, fetch_inputs and main

## Goal
`src/aiplatform/jobs/__main__.py` is the entry the queue runs for `draft`, `triage` and
`summarize` jobs. Write the bodies of `parse_spec`, `fetch_inputs` and `main` exactly as their
docstrings say, and tests. Write function bodies only: do not change any docstring, signature,
constant or the module docstring (a pin test checks them). `ShimModel.complete` is another
task's: leave its stub. NEVER edit `tests/aiplatform/test_pivot_contracts.py` (it is outside allowed_paths and the
task fails if you touch it). If its pin test fails, you changed a docstring, signature,
constant or parameter name: put it back exactly as it was. When done, no `_not_written("jr1-job-entry")` call may remain (keep
`_not_written` itself: `ShimModel` still uses it). Remove the `# noqa: DOC502` comments on the
two functions you write, and the `_ = ...` lines.

## Read only these
- `cat src/aiplatform/jobs/__main__.py`
- `sed -n 45,60p src/aiplatform/jobs/draft_runner.py` (`DraftJob`) and `sed -n 217,240p` (`run`)
- `grep -n "def parse_front\|def front_value" -A25 scripts/local-coder/task_queue.py` (copy the
  front matter rules; do not import task_queue)
- `grep -n "def load\|class PersonaError" -A6 src/aiplatform/personas.py`
- `grep -n "class VaultCallError\|class AivaultClient\|def read\|class AivaultDraftWriter" -A4 src/aiplatform/aivault/client.py`

## Notes
- `main` builds `DraftJob(id=, kind=, persona=<loaded Persona>, cls=<DataClass>, title=,
  instructions=, inputs=<texts>)`. Map `data_class` with `INPUT_CLASSES`; anything else
  (including `restricted`) is an error result before any vault call.
- Print the result with `print(json.dumps(result))`, one line.
- Import `run` from `aiplatform.jobs.draft_runner` and `AivaultClient`, `AivaultDraftWriter`,
  `VaultCallError` from `aiplatform.aivault.client`.

## Tests (`tests/aiplatform/test_jobs_entry.py`, about 10)
Use made-up note text, never real names. A fake client class with `read(cls, rel)` that
records calls and returns `{"rel": rel, "text": "..."}`.
1. `parse_spec` reads id, job, persona, data_class, title (and title falling back to id).
2. Instructions stop at the next `## ` heading; inputs parse `- internal:projects/a.md`.
3. `parse_spec` raises ValueError for: no front matter, missing persona, empty instructions,
   input class `secret`.
4. `fetch_inputs` returns texts in order; a `restricted` input raises before ANY read (the fake
   records no calls); an `internal` input on a `public` job raises.
5. `main` with a missing key env prints `{"ok": false, ...}` and returns 1 (use
   `monkeypatch.delenv`, `capsys`).
6. `main` with `data_class: restricted` returns 1 and never constructs a client (monkeypatch
   `AivaultClient` in the module to a class that fails the test if called).
7. `main` end to end with monkeypatched `ShimModel.complete` (returns "Draft text"),
   a fake client, and `personas.load` returning a persona from `tests` helpers or a real file
   under `personas/` (`grep -l "class_max: internal" personas/*.md | head -1`): prints
   `{"ok": true, "draft": ..., "cls": "internal"}` and returns 0.
