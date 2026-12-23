---
id: mh4-watch
kind: feature
risk: R2
priority: 7
steps: 90
minutes: 60
data_class: public
depends_on: [mh3-case-file]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh4_watch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh4_watch.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh4_watch.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh4_watch.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: one look

## Goal
Write the body of `watch` in scripts/local-coder/main_heal.py, exactly as its docstring says. Split it into private helpers and keep each under ruff's limits. Import `heal` inside the function. `overdue` is `now - <the case's since> > DEADLINE`, False without a case. Delete its `_ = ...` and `_not_written(...)` lines. It is the last stub: delete `_not_written` and the NoReturn import too.

## Tests
Create tests/aiplatform/test_mh4_watch.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Use tmp_path with the switch file and a `Tools` of fakes that record their calls and return what the test sets.
- No switch, or a symbolic link of that name: [], and no fake is called.
- Red, jobs ["lint"]. Look 1: "main: checks run again", `rerun` got the head, and the case was saved before `rerun` ran (read it inside the fake). `rerun` raising: "main: rerun refused", and the case is saved too. Look 2, still red: "main: fix requested" and the work item exists. Look 3: []. Then green: "main: green again", the case is closed as "cleared", and the item is cancelled.
- Red, then pending, then green: "main: green again", closed as "flaky".
- Step "fix" for commit A, then newer red commits with a pending one in between, and then a history without A and without a green row: [], and the case and its item are unchanged.
- Step "fix" for commit A, then a history of a red commit above a green one above A: the old case is in `CLOSED` as "cleared", its item is cancelled, and the new case has step "rerun".
- Jobs ["motion (1/8)"]: the second look says "main: needs the Owner"; the case keeps `first` and `opened`, and `since` is new.
- Pending without a case: [] and a "waiting" case. The same head 6 hours and a minute later: "main: needs the Owner". Another head in between starts the time again. Pending, then green: [] and no closed line.
- A rerun that stays pending for more than 6 hours parks.
- `work` a symbolic link: the fix can't be stored, so the case parks.
- Three closed cases with a fix and the same signature in 48 hours: after the rerun it parks.
- `failed_jobs` is asked only about a red head.
- `CHECKED` exists after every look that worked, also a "wait", with a fresh time. `history` raising or giving []: ["main: not checked"], and its time stays. No line holds the exception's marker text, a job name or a commit.

## Read only these
- `sed -n '/^def watch(/,$p' scripts/local-coder/main_heal.py`
- `sed -n '/^CASE/,/^def next_step/p' scripts/local-coder/main_heal.py`
- `grep -n '^def signature\|^def limits_ok' -A6 scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
