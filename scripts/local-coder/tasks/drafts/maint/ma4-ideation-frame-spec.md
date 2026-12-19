---
id: ma4-ideation-frame-spec
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
allowed_paths:
  - src/aiplatform/ideation/planner.py
  - tests/aiplatform/test_ideation_frame_spec.py
checks:
  - python -m pytest -q tests/aiplatform/test_ideation_frame_spec.py
  - ruff check src/aiplatform/ideation/planner.py tests/aiplatform/test_ideation_frame_spec.py
  - ruff format --check src/aiplatform/ideation/planner.py tests/aiplatform/test_ideation_frame_spec.py
---
# Ideation frame_spec: frame an idea note

## Goal
Write the body of `frame_spec()` in `src/aiplatform/ideation/planner.py` exactly as its docstring says.
It returns the framing note's text without writing any file. Create
`tests/aiplatform/test_ideation_frame_spec.py` with the tests below.

## Read only these
- `sed -n '/^def frame_spec(/,/^$/p' src/aiplatform/ideation/planner.py` (the frame_spec stub).
- `sed -n '/^class Idea/,/^def /p' src/aiplatform/ideation/ideas.py` (Idea dataclass fields).

## Rules
- Do not change any docstring, signature, constant or dataclass. In `frame_spec()` remove only the
  `_not_written(...)` line and replace with the implementation.
- Standard library only. No network, no new files other than the test file.
- The framing note format:
  - Line 1: `# Frame: <title>`
  - Line 2: blank
  - Line 3: `## Idea`
  - Line 4: blank
  - Line 5: `id: <id>`
  - Line 6: `slug: <slug>`
  - Line 7: `state: <state>`
  - Line 8: `data_class: <data_class>`
  - Line 9: `cloud: <cloud>`
  - Line 10: blank
  - Line 11: `## Summary`
  - Line 12: blank
  - Line 13: `<summary>`
- The function returns plain text, not a queue spec. No front matter, no persona, no allowed paths.
- `cloud` is rendered as `"True"` or `"False"` (Python bool str representation).

## Tests to write
1. An Idea with `id="I-001"`, `slug="my-feature"`, `title="My Feature"`,
   `summary="A new feature"`, `state="CAPTURED"`, `data_class="public"`,
   `cloud=False` produces the correct text format.
2. The title line is `# Frame: My Feature`.
3. The summary section contains `A new feature`.
4. The cloud line is `cloud: False`.
5. An Idea with `cloud=True` has `cloud: True`.
6. The output ends with exactly one newline.
7. The output contains all Idea fields: id, slug, state, data_class, cloud.
8. An Idea with `title="Another Idea"`, `summary="Another summary"` produces different text.
9. The output is a string, not None.
10. The framing note does not contain any front matter markers (no `---`).
