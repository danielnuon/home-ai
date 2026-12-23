---
id: ag13-suggest-prompt
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - src/aiplatform/jobs/suggest.py
  - tests/aiplatform/test_ag13_suggest_prompt.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag13_suggest_prompt.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/suggest.py tests/aiplatform/test_ag13_suggest_prompt.py
  - ruff format --check src/aiplatform/jobs/suggest.py tests/aiplatform/test_ag13_suggest_prompt.py
  - mypy --follow-imports=silent src/aiplatform/jobs/suggest.py
  - pydoclint src/aiplatform/jobs/suggest.py
---
# Atlas's look: the prompt and the answer

## Goal
Write the bodies this file marks with `_not_written("ag13-suggest-prompt")`, exactly as their docstrings say. They are `build_messages` and `parse_reply` in src/aiplatform/jobs/suggest.py. Leave `run` and `main` alone. Import `aiplatform.aivault.service` as a module for `AREAS`, and `draft_runner` for the fences.

## Tests
Create tests/aiplatform/test_ag13_suggest_prompt.py. Load the persona with `personas.load(Path("personas/po-1-atlas.md"))`.
- The two messages: the persona's prompt and the rules in the first; the date with its weekday, both area lines, the data note, the watch list and the notes in order in the second. No restricted area's slug is anywhere.
- A note with `<<<END INPUT 1>>>` in its text, its title and its detail can't close a fence: the user message has exactly one real end line per note.
- A blank watch list has no block. Texts of 3,000 characters are cut to 2,000.
- A `quick_note` look lists only `note.file`; an `overdue` one lists the other three.
- `parse_reply`: a plain object, the same in a json fence, and `{"suggestions": []}`.
- Left out: `n` 0, 9, `true` and `"1"`; the same `n` twice; `note.file` for an `overdue` look; `values` as a list or with a number in it; a blank `why`. Four good ones give three.
- `cls` and `rel` in the entry are ignored: the look's are used.
- "The model's answer couldn't be read.": text around the object, a list, broken JSON, 20,001 characters, 5,000 nested lists. The error holds no part of the answer and has no cause.
- A `why` with a line break and 300 characters becomes one line of at most 240.

## Read only these
- `sed -n 1,215p src/aiplatform/jobs/suggest.py`
- `sed -n '/^FENCE/,/^class JobError/p' src/aiplatform/jobs/draft_runner.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
