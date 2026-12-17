---
id: me2-export-items
kind: feature
priority: 47
steps: 80
minutes: 35
data_class: public
depends_on: [me1-memory-note]
allowed_paths:
  - src/aiplatform/vault/memory_export.py
  - tests/aiplatform/test_vault_memory_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_memory_export.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/memory_export.py tests/aiplatform/test_vault_memory_export.py
  - ruff format --check src/aiplatform/vault/memory_export.py tests/aiplatform/test_vault_memory_export.py
  - mypy src/aiplatform/vault/memory_export.py
---
# Memory export: write `export_items`

## Goal
Write the body of `export_items` in `src/aiplatform/vault/memory_export.py` exactly as its
docstring says, then delete the now-unused `_not_written` function and its `NoReturn` import.
Add tests to `tests/aiplatform/test_vault_memory_export.py` (append; keep the existing tests).

## Read only these
- `grep -n "def export_items" -A25 src/aiplatform/vault/memory_export.py`
- `grep -n "^def test" tests/aiplatform/test_vault_memory_export.py` (names only) and the first
  40 lines of that file for its helpers.

## Rules
- Do not change docstrings, signatures or constants (pinned by
  `tests/aiplatform/test_pivot_contracts.py`). `memory_note` stays as it is.
- Restricted-domain items are skipped by checking the domain before calling `memory_note`
  (or by catching only that case); any other `MemoryExportError` must propagate.

## Tests to add (about 6)
1. Three active items come back sorted by rel.
2. A `proposed` and a `superseded` item are skipped.
3. A restricted-domain item ("tax") is skipped and the others are returned.
4. An item missing `text` raises `MemoryExportError`.
5. An empty list gives `[]`.
6. Hypothesis: for 0-10 active items with distinct ids `m0..m9` and texts from
   `st.text(min_size=1, max_size=80)` filtered to have a letter or digit, all rels are
   distinct and every text parses with `parse_note`.
Run `ruff format` on both files before finishing.
