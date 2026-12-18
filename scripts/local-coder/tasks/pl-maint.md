---
id: pl-maint
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - scripts/local-coder/tasks/drafts/maint/
  - src/aiplatform/maintenance/scan.py
checks:
  - ls scripts/local-coder/tasks/drafts/maint/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/maint/*.md')]"
  - ruff check src/aiplatform/maintenance/scan.py
  - ruff format --check src/aiplatform/maintenance/scan.py
---
# Plan: maintenance and ideation

## Goal
You are the factory's planner (spec v2 9.3.1 step 3, decision 259). Turn the brief below into
(1) the interface stub file(s) listed under `allowed_paths`, with full docstrings and
`_not_written("<task id>")` bodies, and (2) 3 to 5 task specs in
`scripts/local-coder/tasks/drafts/maint/<task-id>.md` that a coding agent with a 32k context can
each finish alone. A reviewer checks your drafts before they are queued, so be precise rather
than long. Do not write any function bodies.

## Brief
Spec v2 14 (decision 261). Maintenance: `src/aiplatform/maintenance/findings.py` is
built (read its function list with `grep -n '^def ' `). Plan: a nightly scan runner
`src/aiplatform/maintenance/scan.py` stub (`checks() -> list[dict]` the v1 18.4 checks that
are already tools in the repo: ruff, mypy, vulture, pytest with reruns for flakes, pip-audit;
`run_check(name, runner) -> list[dict]` findings; `to_request(finding) -> str` a factory
request text with the failing test as the requirement). Ideation: `src/aiplatform/ideation/`
is built (read `grep -n '^def ' src/aiplatform/ideation/ideas.py`); plan `frame_spec(idea) ->
str` (a planner job that frames an idea note) and `promote(idea) -> str` (request text).
5 to 7 specs.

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
