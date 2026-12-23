---
id: xp1e-private-ids-iterable
kind: fix
risk: R2
priority: 2
steps: 40
minutes: 30
data_class: public
depends_on: [xp1d-load-salt]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1a_private_ids.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1a_private_ids.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1a_private_ids.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1a_private_ids.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: private_ids must read its input once

## Goal
`private_ids` in scripts/local-coder/export_privacy.py takes an `Iterable` but reads `tasks` twice. A generator is empty the second time, so no job counts as private and the private ids would reach the export.
1. Build `task_map` first, then make the first set from `task_map.values()`, never from `tasks` again.
2. A record whose `depends_on` or `replaced_by` is None raises TypeError today. Use `t.get("depends_on") or []` and `pt.get("replaced_by") or []`.
Change nothing else: no docstring, signature or constant, and no other function.

## Tests
Add to `TestPrivateIds` in tests/aiplatform/test_xp1a_private_ids.py:
- Three tasks (public "p" that depends on "r", restricted "r" with `replaced_by: ["q"]`, public "q") passed as a generator expression give exactly `{"p", "q", "r"}`; the same tasks as a list give the same set.
- A restricted and a public task that both have `depends_on: None` and `replaced_by: None` give exactly the restricted one's id.

## Read only these
- `sed -n '/^def private_ids(/,/^def load_salt(/p' scripts/local-coder/export_privacy.py`
- `sed -n '/^class TestPrivateIds/,/^class TestNeutralId/p' tests/aiplatform/test_xp1a_private_ids.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py. No network, no new packages, only made-up values.

## Done when
All checks pass.
