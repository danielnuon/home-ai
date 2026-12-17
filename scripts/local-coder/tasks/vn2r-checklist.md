---
id: vn2r-checklist
kind: feature
priority: 21
steps: 110
minutes: 45
data_class: public
replaces: [vn2-checklist]
allowed_paths:
  - src/aiplatform/vault/notes.py
  - tests/aiplatform/test_vault_checklist.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_checklist.py
  - ruff check src/aiplatform/vault/notes.py tests/aiplatform/test_vault_checklist.py
  - ruff format --check src/aiplatform/vault/notes.py tests/aiplatform/test_vault_checklist.py
  - python -m pytest -q tests/aiplatform/test_vault_interfaces.py
---
# Vault note checklists: write `checklist`

## Goal
Spec v2 §7.2: checklist lines in a note body are tasks. Write the body of `checklist` in
`src/aiplatform/vault/notes.py` and its tests.

## How to work
- Find the function with `grep -n "def checklist" src/aiplatform/vault/notes.py`, then read
  ONLY from 10 lines above it to 20 lines below it with `sed -n`. Also read the `Task` dataclass (`grep -n "class Task"`, read 10 lines)
  and lines 1-25 (imports). Do not read other files or functions.
- Replace ONLY the two lines `_ = (body, first_line)` and `_not_written("vn2-checklist")`
  with the body. Do not change any docstring, constant, other function or import order
  (`tests/aiplatform/test_vault_interfaces.py` pins them). Keep `_not_written`.
- Standard library only. A module-level compiled regex is fine, named `_TASK`.

## Tests (new file `tests/aiplatform/test_vault_checklist.py`, about 10 tests)
Import `from aiplatform.vault.notes import Task, checklist`. One-line docstring per test.
1. `"- [ ] Buy filter\n- [x] Call\n"` with first_line 5 gives
   `(Task("Buy filter", False, 5), Task("Call", True, 6))`.
2. `*` and `+` bullets and `[X]` work.
3. Indented tasks (`"    - [ ] sub"`) count.
4. Not tasks: `"- [] a"`, `"-[ ] a"`, `"- [ ]"`, `"- [ ]   "`, `"- [y] a"`, `"1. [ ] a"`
   (parametrize, each gives `()`).
5. Tasks inside a ```` ``` ```` fenced block, and inside a `~~~` block, are skipped; tasks
   after the closing fence count again.
6. An unclosed fence skips everything after it.
7. Text keeps inner spaces and is stripped at the ends: `"- [ ]  a  b "` gives `"a  b"`.
8. Line numbers count blank lines.
9. Empty body gives `()`.
10. Hypothesis `@given(st.text(max_size=300))`: never raises; every task's text is
    non-empty and has no newline; lines are increasing.

