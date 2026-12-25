---
id: ag15-suggest-times
kind: feature
risk: R2
priority: 70
steps: 50
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/suggest_schedule.py
  - tests/aiplatform/test_ag15_suggest_times.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag15_suggest_times.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/suggest_schedule.py tests/aiplatform/test_ag15_suggest_times.py
  - ruff format --check scripts/local-coder/suggest_schedule.py tests/aiplatform/test_ag15_suggest_times.py
  - mypy --follow-imports=silent scripts/local-coder/suggest_schedule.py
  - pydoclint scripts/local-coder/suggest_schedule.py
---
# Queue: when Atlas looks for suggestions

## Goal
Write the bodies this file marks with `_not_written("ag15-suggest-times")`, exactly as their docstrings say. It is `due` in scripts/local-coder/suggest_schedule.py. `_not_written` and its import go too.

## Tests
Create tests/aiplatform/test_ag15_suggest_times.py. Load the module as tests/aiplatform/test_local_queue.py loads the queue. `tmp_path` has an `inbox` folder.
- 06:00, 06:01 and 07:00 give `suggest-2026-12-23-0600`; 05:59 and 07:01 give `""`. 12:30 and 17:30 have their own ids.
- The same time again gives `""` and no second file. The next day gives a new one.
- The spec: `spec_check.problems` finds nothing, and `aiplatform.jobs.__main__.parse_spec` reads kind `suggest`, persona `po-1-atlas` and class `internal`.
- A state file with broken JSON, a list, a number as `last`: counts as empty.
- `os.replace` failing for the spec: OSError, the inbox has no file, no temporary file stays, and the next call gives `""` (a look is skipped, not repeated).
- The inbox never holds a file that doesn't end in `.md`.

## Read only these
- `cat scripts/local-coder/suggest_schedule.py`
- `sed -n 1,33p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
