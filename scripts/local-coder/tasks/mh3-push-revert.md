---
id: mh3-push-revert
kind: feature
risk: R2
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [mh2-fix-item]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh3_push_revert.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh3_push_revert.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh3_push_revert.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh3_push_revert.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: push the revert

## Goal
Write the body of `push_revert` in scripts/local-coder/main_heal.py, exactly as its docstring says: one `git([...])` call per step, in that order, with a `tempfile.TemporaryDirectory`. Check every id with `re.fullmatch` before the first call. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_mh3_push_revert.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Use real git in tmp_path: a bare `origin`, a clone `checkout` with `user.name` and `user.email` set in its config (made-up values) and commits on `main` that are pushed. The `git` helper runs `subprocess.run(["git", "-C", checkout, *args], ...)`, raises OSError on a non-zero exit and records its arguments.
- Two bad commits after a good one: the pushed branch `local/revert-<12>` has the tree of the good commit (`rev-parse <x>^{tree}`), one parent, `main`'s head, and the returned id is its commit. The message has the title, both ids and the Status-Unchanged line.
- The checkout's own branch, HEAD and files are as before, `git worktree list` shows one entry, and an uncommitted file in the checkout stays.
- Calling it twice works and moves the branch.
- A revert that conflicts (revert only the older of two commits that changed the same line; put a third id in front that changed another file): OSError, no such branch in origin, one worktree.
- `worktree remove` failing doesn't hide the result.
- [] and a short id: ValueError with no git call.

## Read only these
- `sed -n '/^def push_revert(/,/^def read_case(/p' scripts/local-coder/main_heal.py`
- `sed -n '/^def revert_name(/,/^def push_revert(/p' scripts/local-coder/main_heal.py`
- `sed -n '/^Git = /,/^"""/p;/^Git = /,+3p' scripts/local-coder/main_heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
