---
id: ob4-brain-decisions
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [ob3b-outbox-faults]
gates: [done:ob2-collect]
allowed_paths:
  - src/control_center/backends/outbox.py
  - tests/control_center/test_ob4_brain_decisions.py
checks:
  - python -m pytest -q tests/control_center/test_ob4_brain_decisions.py tests/control_center/test_ob3_brain_outbox.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/outbox.py tests/control_center/test_ob4_brain_decisions.py
  - ruff format --check src/control_center/backends/outbox.py tests/control_center/test_ob4_brain_decisions.py
  - mypy --follow-imports=silent src/control_center/backends/outbox.py
  - pydoclint src/control_center/backends/outbox.py
---
# Brain: hand the Owner's approval or cancel to the queue

## Goal
In src/control_center/backends/outbox.py write the bodies of `Outbox.approve` and `Outbox.cancel`, exactly as their docstrings say. Delete only those functions's `_ = ...` and `_not_written(...)` lines and, where present, its `# noqa: DOC502 ...` comment. `_drop` adds `.md` to every name, so change it: its `kind` becomes everything after the item and a dot ("request.md", "approved.json", "cancelled.json"), and `request` passes "request.md". Use it for both. They are the last stubs: delete `_not_written` and the NoReturn import too. No route calls them yet.

## Tests
Create tests/control_center/test_ob4_brain_decisions.py. Use tmp_path as the folder.
- approve writes <item>.approved.json that parses to exactly {"version": 1, "digest": digest}; cancel writes <item>.cancelled.json that parses to exactly {"version": 1}.
- A digest of 63 or 65 digits, upper case, a "g", or a trailing newline is refused and nothing is written.
- `request` still writes <item>.request.md, and for "a\ud800b" the RefusedError has `__suppress_context__` True.
- A bad item is refused by both. A second approve raises ConflictError and keeps the first file's bytes.
- Round trip with the queue's side: load scripts/local-coder/outbox.py by path, write a request, an approval and a cancel for one item, call `collect` and check work/<item>/ holds the three files. Hand over the request and collect it before the other two.

## Read only these
- `cat src/control_center/backends/outbox.py`
- `sed -n '/^def collect/,$p' scripts/local-coder/outbox.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values.

## Done when
All checks pass.
