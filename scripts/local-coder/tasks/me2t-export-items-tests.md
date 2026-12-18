---
id: me2t-export-items-tests
replaces: [me2-export-items]
kind: test
priority: 47
steps: 60
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_vault_memory_export_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_memory_export_items.py tests/aiplatform/test_pivot_contracts.py
  - ruff check tests/aiplatform/test_vault_memory_export_items.py
  - ruff format --check tests/aiplatform/test_vault_memory_export_items.py
---
# Memory export: tests for `export_items`

## Goal
`export_items` in `src/aiplatform/vault/memory_export.py` is written. Create the NEW file
`tests/aiplatform/test_vault_memory_export_items.py` with about 6 tests. Change no other file.
Do not open the other memory export test file.

## What the function does (do not read the module; this is all you need)
```python
from aiplatform.vault.memory_export import MemoryExportError, export_items
from aiplatform.vault.notes import parse_note  # parse_note(text, rel=rel, cls=DataClass.INTERNAL)
from aiplatform.tool_server.identity import DataClass
```
- Input: an iterable of dicts. Output: a list of `(rel, text)` tuples sorted by `rel`.
- Items whose `"status"` is not `"active"` are skipped.
- Items whose `"domain"` is a restricted domain (use `"tax"`) are skipped, not an error.
- Any other missing field (`id`, `text`, `created`, `updated` must be strings) raises
  `MemoryExportError`.
- `rel` is `notes/memory/<slug of text>-<id>.md`, e.g. text "Zed", id "m2" gives
  `notes/memory/zed-m2.md`.

A valid item:
```python
{
    "id": "m1",
    "scope": "owner",
    "domain": "home",
    "kind": "fact",
    "text": "Zed",
    "status": "active",
    "created": "2026-12-01T10:00:00Z",
    "updated": "2026-12-02T11:30:00Z",
}
```

## Tests to write
1. Three active items with texts "Zed", "Alpha", "Mid" come back in rel order (alpha, mid, zed).
2. A `proposed` and a `superseded` item are skipped; only the active one is returned.
3. A `"tax"` domain item is skipped and the other two are returned.
4. An active item with no `"text"` key raises `MemoryExportError` (`pytest.raises`).
5. `export_items([])` is `[]`.
6. Hypothesis: for 0-10 active items with ids `m0..m9` and texts from
   `st.text(min_size=1, max_size=80).filter(lambda t: any(c.isalnum() for c in t))`, all rels
   are distinct and every text parses with `parse_note(text, rel=rel, cls=DataClass.INTERNAL)`.

Give every test a one-line docstring and `-> None`. Run `ruff format` on the file before finishing.
