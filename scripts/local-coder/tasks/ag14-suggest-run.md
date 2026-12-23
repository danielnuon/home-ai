---
id: ag14-suggest-run
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 50
data_class: public
depends_on: [ag13-suggest-prompt]
allowed_paths:
  - src/aiplatform/jobs/suggest.py
  - tests/aiplatform/test_ag14_suggest_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag14_suggest_run.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/suggest.py tests/aiplatform/test_ag14_suggest_run.py
  - ruff format --check src/aiplatform/jobs/suggest.py tests/aiplatform/test_ag14_suggest_run.py
  - mypy --follow-imports=silent src/aiplatform/jobs/suggest.py
  - pydoclint src/aiplatform/jobs/suggest.py
---
# Atlas's look: run it

## Goal
Write the bodies this file marks with `_not_written("ag14-suggest-run")`, exactly as their docstrings say. They are `run` and `main` in src/aiplatform/jobs/suggest.py. No other stub is left after this one, so `_not_written` and what only it needs go too. Reuse from `aiplatform.jobs.__main__` (import the module) `ShimModel`, `MODEL_KEY_ENV`, `DEFAULT_PERSONAS` and `parse_spec`; don't copy them.

## Tests
Create tests/aiplatform/test_ag14_suggest_run.py with a fake client and a fake model.
- Two candidates, one pick: one `suggest` call with that item, and the counts.
- No candidates: no read and no model call. Every read refused: no model call. No pick: no `suggest` call. One read refused: the other note is number 1.
- A persona without `notes.read`, and one with `class_max` public: ValueError before any call.
- `main` with a good spec, `AivaultClient` and `ShimModel` patched: one JSON line, status 0.
- `main` with another persona in the spec, `data_class: public`, no key, a persona that is a link, a vault error, a model error, and a reply that isn't JSON: one line with the fixed sentence, status 1. Put a note's text into each error's message and check it isn't printed.

## Read only these
- `sed -n '/^def run/,$p' src/aiplatform/jobs/suggest.py`
- `sed -n 1,35p src/aiplatform/jobs/suggest.py`
- `sed -n '/^def _prepare/,/^def main/p' src/aiplatform/jobs/__main__.py`
- `sed -n '/^class ShimModel/,/^    def complete/p' src/aiplatform/jobs/__main__.py`
- `sed -n '/^class JobSpec/,/^def parse_spec/p' src/aiplatform/jobs/__main__.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
