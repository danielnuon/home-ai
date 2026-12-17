---
id: vn1t-front-matter-tests
kind: test
priority: 20
steps: 90
minutes: 40
data_class: public
replaces: [vn1-front-matter]
allowed_paths:
  - tests/aiplatform/test_vault_front_matter.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_front_matter.py
  - ruff check tests/aiplatform/test_vault_front_matter.py
  - ruff format --check tests/aiplatform/test_vault_front_matter.py
  - python -m pytest -q tests/aiplatform/test_vault_interfaces.py
---
# Tests for vault note front matter (`split_front_matter`)

## Goal
Spec v2 §7.2. Claude wrote `split_front_matter` in `src/aiplatform/vault/notes.py`. Write its
tests in a new file `tests/aiplatform/test_vault_front_matter.py`.

## How to work
- Read ONLY the docstring of `split_front_matter`: run
  `grep -n "def split_front_matter" src/aiplatform/vault/notes.py` and read 30 lines from there
  with `sed -n`. Do not read the function body or other files.
- Write tests only. Do not change any file under `src/`. If a test you wrote fails
  because the code is wrong, keep the test, mark it `@pytest.mark.xfail(strict=True,
  reason="...")` with the reason in one line, and say so in your final message.
- Every test function has a one-line docstring and `-> None`. Use plain `assert`.
- Tests must check real values (exact results), not just "no exception" or "is a list".
- Run `ruff format` on your test file before finishing.

## Tests (about 11)
Import `from aiplatform.vault.notes import FIELDS, NoteError, split_front_matter`.
1. `"---\ntype: project\narea: home-yard\n---\n# Roof\nbody\n"` gives
   `({"type": "project", "area": "home-yard"}, "# Roof\nbody\n", 5)`.
2. No front matter: `"# Hi\n"` gives `({}, "# Hi\n", 1)`.
3. `\r\n` line endings give the same values and body line as `\n`.
4. `"---\ntags:\n  - a\n- b\ntype: note\n---\n"` gives values `{"type": "note"}`.
5. `next_action: "Call the roofer"` and `asset: 'honda-crv'` lose their quotes; a value `"a'`
   (mismatched) keeps both quote characters.
6. `due:` with an empty value is left out of the result.
7. Parametrize over `[a]`, `{a: 1}`, `&x`, `*x`, `!!python/object x`, `|`, `>` as the `type`
   value: each raises NoteError.
8. A repeated known key raises NoteError; a repeated unknown key (`foo`) does not.
9. Parametrize: no closing `---`; a line `not a key`; an indented `  - x` right under
   `type: note`. Each raises NoteError.
10. A `title`-less note with a value of exactly 500 characters for `next_action` is kept; 501
    raises NoteError.
11. Hypothesis `@given(st.text(max_size=300))` on `"---\n" + s + "\n---\nbody"`: the call
    returns or raises NoteError (catch only NoteError), and every returned key is in FIELDS.

