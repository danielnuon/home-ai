---
id: pl-integrator
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
depends_on: [mp3-revert-plan]
allowed_paths:
  - scripts/local-coder/tasks/drafts/integrator/
  - scripts/local-coder/github_client.py
  - scripts/local-coder/integrator.py
checks:
  - ls scripts/local-coder/tasks/drafts/integrator/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/integrator/*.md')]"
  - ruff check scripts/local-coder/github_client.py scripts/local-coder/integrator.py
  - ruff format --check scripts/local-coder/github_client.py scripts/local-coder/integrator.py
---
# Plan: the integrator (merge script)

## Goal
You are the factory's planner (spec v2 9.3.1 step 3, decision 259). Turn the brief below into
(1) the interface stub file(s) listed under `allowed_paths`, with full docstrings and
`_not_written("<task id>")` bodies, and (2) 4 to 6 task specs in
`scripts/local-coder/tasks/drafts/integrator/<task-id>.md` that a coding agent with a 32k context can
each finish alone. A reviewer checks your drafts before they are queued, so be precise rather
than long. Do not write any function bodies.

## Brief
The integrator merges approved factory branches to `main` without Claude (spec v2 9.3.2).
Two stub files. `scripts/local-coder/github_client.py`: a class `GitHub(repo, token, transport)`
where `transport(method, path, body) -> (status, json)` is injected (tests pass a fake). Methods:
`open_pr(head, title, body) -> int` (base `main`; returns the number; if a PR for `head` is
already open, return its number), `pr_files(number) -> list[str]` (paged by 100),
`check_state(sha, name="ci") -> str` ("success", "failure", "pending" or "missing", from
`/commits/<sha>/check-runs`), `merge(number, sha) -> str` (squash; returns the merge sha; raises
on 405/409), `main_sha() -> str`. Leave `urllib_transport` and `token_from_keychain` as stubs
named for Claude (`_not_written("claude")`): they hold the token and are R2.
`scripts/local-coder/integrator.py`: a JSON ledger at `queue/integrator.json` (`merges`: list of
`merge_policy.MergeRecord` fields, `seeded`: list of bools, `prs`: task id -> PR number);
`load_ledger(path)`, `save_ledger(path, ledger)` (atomic: write temp then `os.replace`);
`ready(status) -> list[dict]` (tasks from the queue's `status.json` in state `review` whose
`review` field is `approve` and that have a `risk`); `pr_text(task) -> tuple[str, str]`;
`step(task, gh, ledger, patterns, today, allow_r1) -> merge_policy.Decision` (open or find the
PR, protected check with `diffcheck.protected_hits`, CI state, `merge_policy.brake` and
`decide`, merge when told, record the `MergeRecord`); `main(argv)` runs one pass. Write 4 to 6
specs; the GitHub methods get a fake transport in tests.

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
