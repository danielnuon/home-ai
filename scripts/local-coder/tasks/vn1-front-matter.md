---
id: vn1-front-matter
kind: feature
priority: 20
data_class: public
allowed_paths:
  - src/aiplatform/vault/notes.py
  - tests/aiplatform/test_vault_front_matter.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_front_matter.py tests/aiplatform/test_vault_interfaces.py
  - ruff check src/aiplatform/vault/notes.py tests/aiplatform/test_vault_front_matter.py
  - ruff format --check src/aiplatform/vault/notes.py tests/aiplatform/test_vault_front_matter.py
---
# Vault note front matter: write `split_front_matter`

## Goal
Spec v2 §7.2: vault notes are Markdown with a small front matter block. Write the body of
`split_front_matter` in `src/aiplatform/vault/notes.py` and its tests.

## How to work
- Read ONLY `sed -n 1,115p src/aiplatform/vault/notes.py`. The docstring of
  `split_front_matter` (lines 84-112) is the full contract. Do not read other files.
- Replace ONLY the two lines `_ = text` and `_not_written("vn1-front-matter")` with the body.
  Do not change any docstring, constant, class, import order, or any other function.
  `tests/aiplatform/test_vault_interfaces.py` pins them and fails if you do.
- Keep `_not_written`; a later task deletes it.
- Remove the `# noqa: DOC502 ...` comment on the closing docstring line of this function
  only (your body now raises). Nothing else on that line changes.
- Use only the standard library (`re` is fine; add `import re` at the top with the other
  imports, sorted). No YAML library, no `eval`.
- Keep the function under ruff's limits (complexity 10, 50 statements): put the per-line
  handling in one private helper `_front_line(...)` if needed.

## Tests (new file `tests/aiplatform/test_vault_front_matter.py`, about 10 tests)
Import `from aiplatform.vault.notes import NoteError, split_front_matter`. Each test has a
one-line docstring. Cover:
1. `"---\ntype: project\narea: home-yard\n---\n# Roof\nbody\n"` gives
   `({"type": "project", "area": "home-yard"}, "# Roof\nbody\n", 5)`.
2. No front matter: `"# Hi\n"` gives `({}, "# Hi\n", 1)`.
3. `\r\n` line endings give the same values as `\n`.
4. Unknown keys are dropped, including an Obsidian list:
   `"---\ntags:\n  - a\n- b\ntype: note\n---\n"` gives `{"type": "note"}`.
5. Quotes: `next_action: "Call the roofer"` and `asset: 'honda-crv'` lose their quotes;
   a value `"a'` (mismatched) keeps its quote characters.
6. Empty value (`due:`) is left out.
7. Each of `[a]`, `{a: 1}`, `&x`, `*x`, `!!python/object x`, `|`, `>` as a value raises
   NoteError (parametrize).
8. A repeated known key raises; a repeated unknown key does not.
9. No closing `---` raises; a line `not a key` raises; an indented line directly under a
   known key (`"---\ntype: note\n  - x\n---\n"`) raises.
10. A value of 501 characters raises; 500 is kept.
11. Hypothesis: `@given(st.text(max_size=300))` on `"---\n" + s + "\n---\nbody"`: the call
    either returns or raises NoteError, never another exception, and every returned key is
    in `FIELDS`.
