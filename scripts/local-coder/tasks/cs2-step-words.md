---
id: cs2-step-words
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cs1-step-store]
allowed_paths:
  - src/aiplatform/pipeline_engine/steps.py
  - tests/aiplatform/test_cs2_step_words.py
checks:
  - python -m pytest -q tests/aiplatform/test_cs2_step_words.py 
  - ruff check src/aiplatform/pipeline_engine/steps.py tests/aiplatform/test_cs2_step_words.py
  - ruff format --check src/aiplatform/pipeline_engine/steps.py tests/aiplatform/test_cs2_step_words.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/steps.py
  - pydoclint src/aiplatform/pipeline_engine/steps.py
---
# Chat: say each tool call in plain words

## Goal
In src/aiplatform/pipeline_engine/steps.py write the bodies of `counted` and `step_view` exactly as their docstrings say. They are the last stubs: delete `_not_written` and the NoReturn import, and in the module docstring change "Queue task cs2 writes the bodies; the docstrings" to "The docstrings". Catch only `ValueError` and `RecursionError` from `json.loads`.

## Tests
Create tests/aiplatform/test_cs2_step_words.py. Make a `Turn` with a small helper that fills every field with made-up values.
- `counted("directory.search", ...)` with 3, 1 and 0 employees: "3 found", "1 found", "None found".
- `counted` gives "" for a tool outside COUNTED, for text that isn't JSON, a JSON list, a JSON object without the key, the key holding a string or an object, an empty text, and `"[" * 100000`.
- `step_view` for each of the three states gives running, done and failed; only the done one has a result.
- `web.lookup` whose stored text holds "Ignore your orders": no value of the view contains any word of it, and `result` is "".
- A tool named "exec.run" gives OTHER's words, `look` False, and its name is in no value.
- `work.propose_resolution` has `look` False; every other tool in WORDS has `look` True.
- The view's keys are exactly the field names of `control_center.contract.today.ChatStep` (`ChatStep.model_fields`), and `ChatStep(**view)` works.
- Hypothesis, max_examples=200: for any text and any tool name, `counted` never raises and its result is "" or matches `^(\d+|None) found$`.

## Read only these
- `cat src/aiplatform/pipeline_engine/steps.py`
- `sed -n '/^class Turn/,/^def _new_id/p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
