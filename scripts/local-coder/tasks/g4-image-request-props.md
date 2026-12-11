---
id: g4-image-request-props
kind: test
priority: 45
allowed_paths:
  - tests/aiplatform/test_image_request_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_image_request_props.py
  - ruff check tests/aiplatform/test_image_request_props.py
  - ruff format --check tests/aiplatform/test_image_request_props.py
---
# Property tests for image.generate argument checks

## Goal
Hypothesis tests for `parse_request` in `src/aiplatform/inference/image_jobs.py` in a new file
`tests/aiplatform/test_image_request_props.py`. Tests only: change no source file.

## How to work
- Read only: `sed -n` the constants block (`SIDES` to `CONTROL`), `_int` and `parse_request` in
  `src/aiplatform/inference/image_jobs.py`. Do not read other files.
- Oracle values as literals, NOT the module's constants: sides `{512, 768, 1024}`, steps 1..8
  (default 4), prompt at most 1000 characters after strip, seed 0..4294967295, data classes
  `{"public", "internal"}`, keys `{"prompt", "width", "height", "steps", "seed", "workspace",
  "data_class"}`, workspace regex `[a-z][a-z0-9_-]{0,31}`.
- Use `from hypothesis import given, settings, strategies as st`; `@settings(max_examples=200)`.
- Base args: `{"prompt": "a cat", "workspace": "personal", "data_class": "internal"}`.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8):
1. Any width/height from `st.integers()`: accepted exactly when both are in the sides set.
2. Any steps from `st.integers()`: accepted exactly when 1..8.
3. Any seed from `st.integers()`: accepted exactly when 0..4294967295.
4. Any extra key from `st.text()` not in the key set: always `ImageError`.
5. Any prompt from `st.text()`: accepted only when `0 < len(p.strip()) <= 1000` and it has no
   character in `\x00-\x08`, `\x0b-\x1f` or `\x7f`; when accepted, `request.prompt == p.strip()`.
6. Any value of any type (`st.one_of(st.none(), st.booleans(), st.floats(), st.text(),
   st.lists(st.integers()))`) for width, steps or seed: `ImageError` (never another exception).
7. Any workspace from `st.text()`: accepted exactly when it fully matches the regex.
8. Any `args` from `st.dictionaries(st.text(), st.integers())`: raises `ImageError` or returns;
   never another exception.

## Do not
Change any source file.

## Done when
Every command under `checks` passes.
