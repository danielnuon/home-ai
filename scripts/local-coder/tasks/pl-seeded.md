---
id: pl-seeded
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - scripts/local-coder/tasks/drafts/seeded/
checks:
  - ls scripts/local-coder/tasks/drafts/seeded/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/seeded/*.md')]"
---
# Plan: the seeded-defect set

## Goal
You are the factory's planner (spec v2 9.3.1 step 3, decision 259). Turn the brief below into
(1) the interface stub file(s) listed under `allowed_paths`, with full docstrings and
`_not_written("<task id>")` bodies, and (2) 5 task specs in
`scripts/local-coder/tasks/drafts/seeded/<task-id>.md` that a coding agent with a 32k context can
each finish alone. A reviewer checks your drafts before they are queued, so be precise rather
than long. Do not write any function bodies.

## Brief
The reviewer's strength is measured by seeding real past bugs back into the code
(spec v2 9.3.2). Write no stub. Write 5 specs, each creating 3 fixtures under
`docs/quality/seeded-defects/<id>/` with `defect.diff` (a unified diff against the current
file that reintroduces the bug), `bug.md` (one paragraph: what is wrong and the test that
catches it) and `meta.json` (`{"id", "path", "commit_fixed", "test"}`). The bugs, from git
history (read each with `git show --stat <sha>` then the relevant hunk only):
a73897f (CSV unbalanced parentheses, OFX double unescape, unclosed OFX blocks: 3 fixtures),
d5cd038 (unpin of an unpinned record still writes a record), 36a8c4f (recurrence gives
December 28 days), c9ed0c6 (scrubber miss), b66d1ca (cash-flow sources crash),
f7df37d (sensor swap divisor), 5b5ec34 (install check chat priority judged wrongly),
eaaf754 (vault safe paths), d5cd038, and 3 of your choice from `git log --grep=fix`.
Each spec's check applies its diffs with `git apply --check` and runs the named test to show it
FAILS with the defect applied (then reverts). `allowed_paths`: the fixture folders only.

## Read only these
- `cat scripts/local-coder/tasks/mu1-changed-lines.md` (a model task spec: copy its layout, front matter keys and level of detail).
- `sed -n '1,90p' scripts/local-coder/review_job.py` (a model interface stub: module docstring,
  constants with docstrings, `_not_written`, one stubbed function with Args/Returns/Raises).
- `sed -n '/^#### 9.3.1/,/^#### 9.3.4/p' docs/spec/build-spec-v2.md | head -c 9000` (the factory rules).

## Rules for the specs you write
- One function, or about 10 tests, per spec; ids are lowercase, at most 40 characters, with a
  2-4 letter prefix shared by the package; chain them with `depends_on` when they edit the same
  file; give each its own new test file.
- Front matter keys exactly as the model; `allowed_paths` lists the stub file and the new test
  file only; `checks` run that test file, `tests/aiplatform/test_factory_contracts.py` if the
  stub is in `scripts/local-coder/`, and ruff check + format on both files.
- "Read only these" uses `sed -n '/^def a(/,/^def b(/p' <file>` ranges, never whole long files.
- Every test is concrete: exact inputs and expected outputs. Ask for a Hypothesis property where
  a function has an invariant (`max_examples` at most 200).
- Anything touching a protected path (spec v2 9.3.3: approval gate, tool server, policy,
  secrets, egress, isolation, aivault, scrubber, burst, persona grants, release applier,
  Control Center auth, `scripts/local-coder/` gates, CI) gets `risk: R2` in its front matter.
- No network in tests. Standard library plus what `pyproject.toml` already has.

## Done when
Every command under `checks` passes.
