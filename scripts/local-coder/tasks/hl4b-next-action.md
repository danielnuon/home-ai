---
id: hl4b-next-action
kind: feature
risk: R1
priority: 7
steps: 70
minutes: 60
data_class: public
depends_on: [hl3-triage]
replaces: [hl4-next-action]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_hl4_next_action.py
checks:
  - python -m pytest -q tests/aiplatform/test_hl4_next_action.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_hl4_next_action.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_hl4_next_action.py
  - mypy --follow-imports=silent scripts/local-coder/heal.py
  - pydoclint scripts/local-coder/heal.py
---
# Self-healing helpers: `next_action`

## Goal
Write the body of `next_action` in scripts/local-coder/heal.py, exactly as the docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment if it has one. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. Leave `_not_written` defined.

Create tests/aiplatform/test_hl4_next_action.py. Load the module the way tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import heal`. Tests:
- Each ACTIONS cause with lineage_repairs 0 and 1 gives its action.
- Any cause other than "infra" with lineage_repairs 2 or 5 gives "park".
- "infra" gives "backoff" with 0 and with 9 repairs.
- An unknown cause gives "park" with 0 repairs.
- lineage_repairs -1 raises ValueError.

## How to edit safely
Earlier attempts ran out of time after changing another function's docstring (`limits_ok`) by accident and then guessing what it had been. So:
1. Before any edit, run `cp scripts/local-coder/heal.py /tmp/heal.orig.py`.
2. Change only the lines between `def next_action(` and the next top-level `def`. Never touch `limits_ok` or any other function.
3. If test_factory_contracts.py fails, do not guess: run `diff /tmp/heal.orig.py scripts/local-coder/heal.py`, then `cp /tmp/heal.orig.py scripts/local-coder/heal.py` and redo step 2.

## Read only these
- `sed -n 1,45p scripts/local-coder/heal.py`
- `sed -n '/^def next_action(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
