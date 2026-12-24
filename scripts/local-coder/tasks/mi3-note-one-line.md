---
id: mi3-note-one-line
kind: fix
risk: R1
priority: 62
steps: 50
minutes: 35
data_class: public
depends_on: [mi2-image-note]
allowed_paths:
  - src/aiplatform/inference/image_note.py
  - tests/aiplatform/test_mi3_note_one_line.py
checks:
  - python -m pytest -q tests/aiplatform/test_mi3_note_one_line.py tests/aiplatform/test_mi2_image_note.py
  - ruff check src/aiplatform/inference/image_note.py tests/aiplatform/test_mi3_note_one_line.py
  - ruff format --check src/aiplatform/inference/image_note.py tests/aiplatform/test_mi3_note_one_line.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_note.py
  - pydoclint src/aiplatform/inference/image_note.py
---
# Image note: refuse model names that break the note

## Why
`image_note` in src/aiplatform/inference/image_note.py refuses a model name that is empty or holds "\n", but accepts "  ", "m\rSeed: 9" and "m\u2028x". The first leaves the Model row blank; the others start a new line in many readers, so a name could fake a row. It also accepts a `created` whose `tzinfo` gives no offset, and then writes a time without one.

## Do
1. Replace the model check with: raise `ValueError("model must be a single non-empty line")` when `model.strip()` is empty or `model.isprintable()` is False.
2. Replace the `created` check with: raise `ValueError("created must be timezone-aware")` when `created.utcoffset()` is None.
Change nothing else.

## Tests
Create tests/aiplatform/test_mi3_note_one_line.py.
- The models "", "  ", "a\nb", "a\rb", "a\u2028b", "a\u0085b" and "a\tb" each raise ValueError matching "model" (parametrize).
- A `created` with a `tzinfo` subclass whose `utcoffset` returns None raises ValueError matching "timezone-aware".
- The whole note, compared as one string, for prompt "a cat", model "FLUX.1 schnell", seed 7 and created 2026-01-15 01:10:45 at offset +05:30:
```
---
type: note
updated: 2026-01-14T19:40:00+00:00
---
# Generated image
Model: FLUX.1 schnell
Seed: 7
Created: 2026-01-15T01:10:45+05:30

a cat
```
There is no newline after "a cat".

## Read only these
- `cat src/aiplatform/inference/image_note.py`
- `sed -n 1,30p tests/aiplatform/test_mi2_image_note.py`

## Boundaries
Edit the source file in place; never rewrite a file you have only partly read. Only the listed paths. Do not change the existing tests: they must still pass. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
