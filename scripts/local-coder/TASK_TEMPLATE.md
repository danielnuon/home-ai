---
id: short-slug
kind: tests        # tests | docs | boilerplate | fix
allowed_paths:     # every file or folder the agent may change; anything else fails review
  - path/to/file.py
checks:            # commands that must pass, run offline in /work
  - python -m pytest -q path/to/test_file.py
  - ruff check path/to/file.py
  - ruff format --check path/to/file.py
---
# One-line imperative title

## Goal
Why this change, in two or three sentences. Name the files to read first.

## Do
Numbered, concrete steps. Give exact names, inputs and expected outputs where you know them.

## Do not
What must not change (other files, public names, behaviour).

## Done when
Every command under `checks` passes, plus anything else that is checkable.
