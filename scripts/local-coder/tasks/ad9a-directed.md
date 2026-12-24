---
id: ad9a-directed
kind: feature
risk: R2
priority: 30
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/directed.py
  - tests/aiplatform/test_ad9a_directed.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad9a_directed.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/directed.py tests/aiplatform/test_ad9a_directed.py
  - ruff format --check scripts/local-coder/directed.py tests/aiplatform/test_ad9a_directed.py
  - mypy --follow-imports=silent scripts/local-coder/directed.py
  - pydoclint scripts/local-coder/directed.py
---
# Queue: which work came through Atlas, and may it merge

## Goal
In scripts/local-coder/directed.py write the bodies of `directed` and `missing_check` exactly as their docstrings say. Leave `pick` and `_not_written` alone.

## Tests
Create tests/aiplatform/test_ad9a_directed.py:
Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import directed`.
- "atlas-1-1c" is directed, "ob2" is not, also when `by_id` is empty; "x-atlas-1" is not.
- A task with `work_item` "atlas-1" is directed whatever its id.
- A fix "fx" that depends on "atlas-1-1c" is directed while that is in review, and not once it is done. Two steps away counts too. A task that depends on a superseded "atlas-1-1c" is directed while its replacement is in review, and not once every replacement is done.
- "p2", listed in the `replaced_by` of "atlas-1-1c", is directed; so is a task that depends on "p2".
- A cycle in depends_on ends. None for depends_on and replaced_by is fine.
- `missing_check` is "" for a task that isn't directed without any verdict. For a directed one it is "" only with as_is, by "claude" or by "codex", for the same sha. It is WAITS for: no record; "fix"; "rejected"; another sha; the record's or the task's sha None or ""; reviewer None, "local" or "claude-second".

## Read only these
- `sed -n '1,/^def pick/p' scripts/local-coder/directed.py`
- `sed -n 1,30p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
