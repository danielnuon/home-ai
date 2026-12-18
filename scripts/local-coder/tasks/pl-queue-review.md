---
id: pl-queue-review
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
gates: [queue-fix-merged, done:dc4-red-check, done:vd2-probe-module, done:rj3-rework-spec, done:mu4-main]
allowed_paths:
  - scripts/local-coder/tasks/drafts/queue-review/
  - config/factory/protected_paths.txt
checks:
  - ls scripts/local-coder/tasks/drafts/queue-review/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/queue-review/*.md')]"
---
# Plan: wiring review, red check and guards into the queue

## Goal
You are the factory's planner (spec v2 9.3.1 step 3, decision 259). Turn the brief below into
(1) the interface stub file(s) listed under `allowed_paths`, with full docstrings and
`_not_written("<task id>")` bodies, and (2) 4 to 6 task specs in
`scripts/local-coder/tasks/drafts/queue-review/<task-id>.md` that a coding agent with a 32k context can
each finish alone. A reviewer checks your drafts before they are queued, so be precise rather
than long. Do not write any function bodies.

## Brief
Start only once tasks dc4, vd2, rj3 and mu4 are merged (this task is gated until then).
Wire the F1 gates into `scripts/local-coder/task_queue.py` (spec v2 9.3.1 steps 5-8).
After a `code` task's checks pass in `verify()`: run `diffcheck.weakened_tests` and
`diffcheck.protected_hits` (patterns from `config/factory/protected_paths.txt` on `origin/main`)
on the patch, and `mutate.py` on its changed lines with the spec's test command; any failure is
an attempt failure with a clear note. Add `review` to `JOBS`. When a code task reaches
`review`, write the review task with `review_job.review_spec` into the inbox. When a review task
finishes, parse `review/verdict.md` with `verdict.parse_verdict`, run its probes in the sandbox
with `verdict.probe_module`, apply `review_job.outcome`: approve -> set the code task's `review`
field to `approve`; rework -> write `review_job.rework_spec` to the inbox; park -> block with
the note. Also write `config/factory/protected_paths.txt` from spec v2 9.3.3. One stub file
is not needed; write 4 to 6 specs that each change one function of `task_queue.py`, every one
with `risk: R2`.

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
