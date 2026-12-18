---
id: pl-planner
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
depends_on: [pl-heal]
allowed_paths:
  - scripts/local-coder/tasks/drafts/planner/
  - scripts/local-coder/repo_map.py
checks:
  - ls scripts/local-coder/tasks/drafts/planner/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/planner/*.md')]"
  - ruff check scripts/local-coder/repo_map.py
  - ruff format --check scripts/local-coder/repo_map.py
---
# Plan: F3: the local planner

## Goal
You are the factory's planner (spec v2 9.3.1 step 3, decision 259). Turn the brief below into
(1) the interface stub file(s) listed under `allowed_paths`, with full docstrings and
`_not_written("<task id>")` bodies, and (2) 3 to 5 task specs in
`scripts/local-coder/tasks/drafts/planner/<task-id>.md` that a coding agent with a 32k context can
each finish alone. A reviewer checks your drafts before they are queued, so be precise rather
than long. Do not write any function bodies.

## Brief
Spec v2 9.3.1 steps 1-3 and 9.3.3 repo map. Stub
`scripts/local-coder/repo_map.py`: `signatures(path_text, path) -> list[str]` (every top-level
and class-level `def`/`class` line with its first docstring line, from `ast`), `repo_map(root,
packages, cap_tokens=6000) -> str` (sorted, cut at about 4 characters per token),
`requirements_spec(request_id, request_text) -> str` and `plan_spec(request_id,
requirements_text, map_text) -> str` (queue specs for `job: plan` tasks under persona
`prd-1-roadmap` and `arc-1-blueprint`), `split_spec(spec_text, reason) -> str` (a planner task
that splits a failed spec into two with `replaces:`). Brain work (New work form, Approve card,
parked card) goes in a separate draft folder `brain/` as specs only, against
`src/control_center/` routes that exist: read `ls src/control_center/backends` first.
5 to 8 specs.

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
