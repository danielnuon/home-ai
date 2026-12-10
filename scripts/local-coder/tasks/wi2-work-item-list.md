---
id: wi2-work-item-list
kind: fix
priority: 41
depends_on: [wi1-work-item-create]
allowed_paths:
  - src/aiplatform/development/work_items.py
  - tests/aiplatform/test_development_list.py
checks:
  - python -m pytest -q tests/aiplatform/test_development_list.py tests/aiplatform/test_development_rules.py
  - ruff check src/aiplatform/development/work_items.py tests/aiplatform/test_development_list.py
  - ruff format --check src/aiplatform/development/work_items.py tests/aiplatform/test_development_list.py
  - mypy src/aiplatform/development/work_items.py
---
# List work items for Work's board

## Goal
`src/aiplatform/development/work_items.py` (spec 17.3, 22 Work page boards, decision 234):
implement `WorkItems.list_items` exactly as its docstring says, and test it in a new file
`tests/aiplatform/test_development_list.py`.

## How to work
- Read only: `grep -n "def \|^class" src/aiplatform/development/work_items.py`, then `sed -n` the
  `list_items` method, `get` and `_item`. Reuse `_item(row)` for each row; do not build
  `WorkItem` by hand. Use one parameterised SQL query (no string formatting of values).
- Insert test rows directly with this helper (verbatim), so tests control `updated` and `state`:

```python
def row(items, wid, product="demo", state="active", updated="2026-12-01T00:00:00+00:00"):
    """Insert a work_items row directly."""
    items.conn.execute(
        "INSERT INTO work_items (id, product, title, origin, risk_class, state, created, updated) "
        "VALUES (?, ?, 'T', 'direct', 'R1', ?, ?, ?)",
        (wid, product, state, updated, updated),
    )
```
- Use the same `items` fixture as `tests/aiplatform/test_development_rules.py` (copy its 4 lines).
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.
- Delete the `_ = (...)` line in `list_items`. Keep `_not_written` (`stage_history` still uses it).

## Do
Tests (about 7):
1. Empty store: `[]`.
2. Order: newest `updated` first; equal `updated` sorted by `id` ascending.
3. `done` and `cancelled` rows are left out by default; `blocked` rows are included.
4. `include_closed=True` includes them.
5. `product="a"` returns only product `a`'s rows; combined with `include_closed`.
6. `paused` comes back as a `bool` (set it with `UPDATE work_items SET paused = 1`).
7. A product name containing `'` (`"o'neil"`) works (parameterised query).

## Do not
Change any other method, `lifecycle.py`, other test files or any signature.

## Done when
Every command under `checks` passes.
