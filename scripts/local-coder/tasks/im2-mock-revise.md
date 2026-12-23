---
id: im2-mock-revise
kind: feature
risk: R1
priority: 5
steps: 60
minutes: 40
data_class: public
depends_on: [im1-mock-ideas]
allowed_paths:
  - src/control_center/backends/mock/ideas.py
  - tests/control_center/test_im2_mock_revise.py
checks:
  - python -m pytest -q tests/control_center/test_im2_mock_revise.py tests/aiplatform/test_pivot_contracts.py tests/control_center/test_im1_mock_ideas.py
  - ruff check src/control_center/backends/mock/ideas.py tests/control_center/test_im2_mock_revise.py
  - ruff format --check src/control_center/backends/mock/ideas.py tests/control_center/test_im2_mock_revise.py
  - mypy --follow-imports=silent src/control_center/backends/mock/ideas.py
  - pydoclint src/control_center/backends/mock/ideas.py
---
# Idea chat: `MockIdeas.revise`

## Goal
In src/control_center/backends/mock/ideas.py write the body of `MockIdeas.revise` in place of its `raise NotImplementedError(...)` line: `NotFoundError` for an unknown id; `ConflictError` unless the idea is "framed", and for a blank text; otherwise add a planner turn with the present `framed` text and an owner turn with `text`, set `framed` to `MOCK_FRAMED` and `rounds_left` from the new turns as the other methods do, store and return it. `recent` is already written; don't change it.

## Tests
Create tests/control_center/test_im2_mock_revise.py:
- revise of a framed idea keeps state "framed", adds exactly those two turns in that order, and `get` returns the same.
- revise of an asking and of a confirmed idea raises ConflictError and leaves the idea unchanged; so does a whitespace-only change; an unknown id raises NotFoundError.
- After revise, confirm still works.
- recent: three ideas come newest first with id, title and state; an idea starting with blank lines gets its first line with text as title, at most 80 characters; IDEAS_SHOWN + 1 ideas give IDEAS_SHOWN rows without the oldest.

## Read only these
- `cat src/control_center/backends/mock/ideas.py`
- `cat src/control_center/contract/ideas.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
