---
id: short-slug
kind: tests        # tests | docs | boilerplate | fix
allowed_paths:     # every file or folder the agent may change; anything else fails review
  - path/to/file.py
checks:            # commands that must pass, run offline in /work
  - python -m pytest -q path/to/test_file.py
  - ruff check path/to/file.py
  - ruff format --check path/to/file.py
  # Front end: web-check types; web-check lint <files>; web-check test <test files>
---
# One-line imperative title

## Goal
Why this change, in two or three sentences. Name the files to read first, as line ranges
(`sed -n 120,180p path`), never whole files: the agent's context is 32k tokens, and a spec that
has it read a long module or test file overflows (the queue then blocks it for a split). Inline
the signatures, constants and table columns it needs; keep to one function or about 10 tests.
Keep everything below the front matter under 2,200 characters when the task asks for code and
tests: 89% of such specs passed at the first attempt, against 62% of longer ones (774 runs to
2026-12-30). When it can't be that short, put the tests in a task of their own that depends on
the code.

## Do
Numbered, concrete steps. Give exact names, inputs and expected outputs where you know them.

## Edge cases (spec 8.9.6 rule 2; required when the target has real logic)
Name the catalog files in `docs/quality/edge-cases/` that apply and list the entries the tests
must cover, as concrete inputs and expected outputs. Say in one line why any other entry of those
files does not apply.

## Property and oracle tests (required when the target has real logic)
For each pure function with a stated invariant, ask for a Hypothesis test (`@given`, at most
`max_examples=200`). Where the standard library already computes the answer (`calendar`,
`zoneinfo`, `decimal`), ask for it as the oracle, or a brute-force reference written a different
way, instead of hand-typed expected values. Give the strategies and the reference verbatim.

## Do not
What must not change (other files, public names, behaviour).

## Done when
Every command under `checks` passes, plus anything else that is checkable.

<!-- Reviewer (Claude): mutation-check the tests, then add probe tests for catalog entries the
tests left out; a failing probe blocks the patch and its input goes into the catalog. A spec that
fails twice is split in two and each half retried once before anyone writes it by hand
(8.9.6 rule 3). Keep a spec to about 10 test cases or about 150 changed lines. -->
