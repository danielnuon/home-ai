---
id: pl-models
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - scripts/local-coder/tasks/drafts/models/
  - scripts/local-coder/replay.py
checks:
  - ls scripts/local-coder/tasks/drafts/models/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/models/*.md')]"
  - ruff check scripts/local-coder/replay.py
  - ruff format --check scripts/local-coder/replay.py
---
# Plan: selector, router, reviewer model

## Goal
You are the factory's planner (spec v2 9.3.1 step 3, decision 259). Turn the brief below into
(1) the interface stub file(s) listed under `allowed_paths`, with full docstrings and
`_not_written("<task id>")` bodies, and (2) 3 to 5 task specs in
`scripts/local-coder/tasks/drafts/models/<task-id>.md` that a coding agent with a 32k context can
each finish alone. A reviewer checks your drafts before they are queued, so be precise rather
than long. Do not write any function bodies.

## Brief
Spec v2 14: selector (v1 8.6) and difficulty router local tiers (v1 8.10).
Read `ls src/aiplatform/inference/selector/` and `grep -n '^def \|^class ' ` on its files.
Plan: a replay harness `scripts/local-coder/replay.py` stub that scores a candidate model on
frozen past tasks (`load_suite(dir) -> list[dict]`, `score(results) -> dict` with accepted
share, review fixes and minutes), the REVIEW-family choice (prefer a different family from the
coder; fall back to a Qwen 27B), and the router's deterministic local tier rule (resident vs.
swapped specialist by request size and kind). Any `models.lock` writer is R2. 4 to 6 specs.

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
