---
id: me1-memory-note
kind: feature
priority: 46
steps: 100
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/vault/memory_export.py
  - tests/aiplatform/test_vault_memory_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_memory_export.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/memory_export.py tests/aiplatform/test_vault_memory_export.py
  - ruff format --check src/aiplatform/vault/memory_export.py tests/aiplatform/test_vault_memory_export.py
  - mypy src/aiplatform/vault/memory_export.py
---
# Memory export: write `memory_note`

## Goal
Spec v2 §7.4: memory items get a read-only Markdown copy in the vault. Write the body of
`memory_note` in `src/aiplatform/vault/memory_export.py` exactly as its docstring says, and
tests in a new file `tests/aiplatform/test_vault_memory_export.py`.

## Read only these
- `sed -n 1,70p src/aiplatform/vault/memory_export.py` (constants and the `memory_note` contract).
- `grep -n "def slug\|def front_matter\|^AREA_FOR_DOMAIN" -A3 src/aiplatform/vault/migrate.py`
  (`slug(text, row_id) -> str`, `front_matter(values: Mapping[str, str | int | None]) -> str`,
  `AREA_FOR_DOMAIN = {"admin": "family-admin", "home": "home-yard", "career": "career",
  "business": "side-projects"}`).
- Restricted domains: `aiplatform.personal.memory.RESTRICTED_DOMAINS` (a set; already imported
  in the module as `_memory`). Use `_memory.RESTRICTED_DOMAINS` and delete the `_ = (...)` line.

## Rules
- Replace ONLY the `_ = (...)` and `_not_written("me1-memory-note")` lines of `memory_note`.
  Leave `export_items` and its stub alone. Do not change docstrings, signatures or constants:
  `tests/aiplatform/test_pivot_contracts.py` pins them.
- Import `slug`, `front_matter`, `AREA_FOR_DOMAIN` from `aiplatform.vault.migrate` inside the
  module top (normal imports). Standard library only otherwise.
- An item is a dict like:
  `{"id": "m1", "scope": "owner", "domain": "home", "kind": "fact", "text": "The gate code is
  on the fridge", "status": "active", "created": "2026-12-01T10:00:00Z", "updated":
  "2026-12-02T11:30:00Z"}` (`domain` may be None).

## Tests (about 8, exact values, one-line docstrings, `-> None`)
1. The example item gives rel `notes/memory/the-gate-code-is-on-the-fridge-m1.md` and text
   exactly:
   ```
   ---
   type: note
   area: home-yard
   updated: 2026-12-02T11:30
   ---

   # The gate code is on the fridge

   The gate code is on the fridge

   Fact · saved 2026-12-01 · memory m1
   ```
2. domain None -> no `area:` line.
3. A 100-character text gives a title of the first 60 characters (stripped).
4. A text with a newline gives a one-line title.
5. Domain "health" (restricted) raises `MemoryExportError`.
6. Missing `created`, or `text` not a string, raises `MemoryExportError`.
7. kind "avoid" -> "Avoid · saved"; an unknown kind "other" -> "other · saved".
8. The text parses: `parse_note(text, rel=rel, cls=DataClass.INTERNAL)` (from
   `aiplatform.vault.notes`, `aiplatform.tool_server.identity`) has `type == "note"`,
   `area == "home-yard"` and title equal to the heading.
Run `ruff format` on both files before finishing.
