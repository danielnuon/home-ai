---
id: mh5-watch
kind: feature
risk: R2
priority: 7
steps: 100
minutes: 65
data_class: public
depends_on: [mh4-case-file]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh5_watch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh5_watch.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh5_watch.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh5_watch.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: one look

## Goal
Write the body of `watch` in scripts/local-coder/main_heal.py, exactly as its docstring says. Split it into private helpers, one per step of the docstring, and keep each under ruff's limits. Import `heal`, `integrator` and `main_watch` inside the functions. Delete its `_ = ...` and `_not_written(...)` lines. It is the last stub: delete `_not_written` and the NoReturn import too.

## Tests
Create tests/aiplatform/test_mh5_watch.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Use tmp_path with the switch file and a ledger from `integrator.save_ledger`, and a `Tools` of fakes that record their calls and return what the test sets.
- No switch, or a symbolic link of that name: [], and no fake is called.
- Red, factory merges only. Pass 1: "main: checks run again", `rerun` got the head, the case is saved. `rerun` raising: "main: rerun refused", and the case is saved too. Pass 2, still red: "main: revert proposed"; `push_revert` got the window newest first; the case holds the revert. Pass 3 with check_state "pending": []. Pass 4 "success": "main: merges undone", `merge` got the number and the revert's id, and the ledger has `reverted` True on exactly the window's merges.
- When `merge` runs, the ledger file already says `reverted`: read it inside the fake.
- `merge` raising three times: "main: revert not merged" each time, then the next pass parks: "main: needs the Owner".
- Red, one commit not in the ledger, jobs ["lint"]: after the rerun "main: fix requested" and the work item exists; the next pass gives []. Jobs ["motion"]: "main: needs the Owner".
- `work` a symbolic link: the fix can't be stored, so the case parks.
- `push_revert` raising with jobs ["test"] asks for a fix; with ["motion"] it parks.
- Green with a case: "main: green again", the case is closed as "flaky" after a rerun. Green without one: []. A pending head: [] and the case stays.
- Three closed cases with the same signature in 48 hours: after the rerun it parks.
- `history` raising: ["main: not checked"]. A broken ledger: the same, and nothing was pushed, opened or merged. No line holds the exception's marker text, a job name or a commit.

## Read only these
- `sed -n '/^def watch(/,$p' scripts/local-coder/main_heal.py`
- `sed -n '/^CASE/,/^def _not_written/p' scripts/local-coder/main_heal.py`
- `sed -n '/^def load_ledger/,/^    """$/p;/^def save_ledger/,/^    """$/p' scripts/local-coder/integrator.py`
- `sed -n '/^def since_last_green(/,/^def response(/p' scripts/local-coder/main_watch.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
