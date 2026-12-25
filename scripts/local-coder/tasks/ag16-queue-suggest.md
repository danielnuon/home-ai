---
id: ag16-queue-suggest
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 50
data_class: public
gates: [done:ag15-suggest-times, done:ag15b-suggest-ids, done:ag14-suggest-run, done:ag12-suggest-service]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_ag16_queue_suggest.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag16_queue_suggest.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ag16_queue_suggest.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ag16_queue_suggest.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue: run Atlas's look

## Goal
In scripts/local-coder/task_queue.py:
1. Add `"suggest"` to `JOBS`, and say in the module docstring what the job is.
2. `_check_draft_spec` also accepts `suggest`.
3. `draft_attempt` starts `aiplatform.jobs.suggest` instead of `aiplatform.jobs` for a `suggest` task; every other argument is the same. Its note then comes from a new function `_suggest_note(stdout: str, returncode: int) -> str`: the one JSON object must have `ok` true and `stored`, `left_out` and `candidates` as whole numbers from 0 to 100 (not `True`), and the note is `f"{stored} new, {left_out} left out, {candidates} looked at"`; anything else raises the same `AttemptFailed` notes as `_draft_note`. A `suggest` task whose data class isn't `internal` fails for good.
4. Call `suggest_schedule.due` as ct3 describes for its own job: a function `_atlas_look(q: Queue) -> None` calls `suggest_schedule.due(q.root, datetime.datetime.now())` and logs `f"queued {id}"` for an id. Any `Exception` is caught (with a comment: a look must never stop the queue) and logged as `f"Atlas's look failed: {type(exc).__name__}"`. `supervise` gets a last keyword argument `look: Callable[[], None] = lambda: None`, called where the occupancy sample is taken (at most once a minute) and never while `draining` is set. `main` passes `look=lambda: _atlas_look(q)` for `run`.

## Tests
Create tests/aiplatform/test_ag16_queue_suggest.py, loading the queue as tests/aiplatform/test_local_queue.py does.
- A `suggest` task runs `aiplatform.jobs.suggest` (patch `subprocess.run` and `shim`), ends well without a branch, and its note has the three numbers. A `draft` task still runs `aiplatform.jobs`.
- `ok` false, exit status 1, text that isn't JSON, `stored` `True`, -1 and `"1"`: AttemptFailed, and the note holds none of the output.
- `data_class: public`: fails for good, and nothing is started.
- `supervise` with an empty queue calls `look` once; while draining, not at all.
- `_atlas_look` with `due` raising `OSError("secret-note.md")`: nothing is raised, and the log has `OSError` and not `secret-note`.

## Read only these
- `sed -n 106,116p scripts/local-coder/task_queue.py`
- `sed -n '/^DRAFT_PATH/,/^def _preflight_or_fail/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise/,/^def queue_code_update/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def main/,$p' scripts/local-coder/task_queue.py`
- `sed -n '/^def due/,$p' scripts/local-coder/suggest_schedule.py`
- `sed -n 1,33p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
