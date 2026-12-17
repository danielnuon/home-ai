---
id: vm1-front-matter-writer
kind: feature
priority: 42
steps: 110
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/vault/migrate.py
  - tests/aiplatform/test_vault_migrate_writer.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_migrate_writer.py tests/aiplatform/test_vault_interfaces.py
  - ruff check src/aiplatform/vault/migrate.py tests/aiplatform/test_vault_migrate_writer.py
  - ruff format --check src/aiplatform/vault/migrate.py tests/aiplatform/test_vault_migrate_writer.py
---
# Vault migration: write `slug` and `front_matter`

## Goal
Spec v2 §10 Phase 2: personal.db rows become vault notes. Write `slug` and `front_matter` in
`src/aiplatform/vault/migrate.py` exactly as their docstrings say, and tests in a new file
`tests/aiplatform/test_vault_migrate_writer.py`.

## How to work
- Read `sed -n 1,80p src/aiplatform/vault/migrate.py`, then grep for `def slug` and
  `def front_matter` and read each function. Do not read `render`.
- For the round-trip tests read only the docstring of `split_front_matter`
  (`grep -n "def split_front_matter" -A 30 src/aiplatform/vault/notes.py`).
- Replace ONLY the `_ = (...)` and `_not_written("...")` lines of the function(s) you write.
  Do not change docstrings, signatures, constants or other functions:
  `tests/aiplatform/test_vault_interfaces.py` pins them and fails if you do.
- Standard library only. Small private helpers are fine (keep ruff's complexity under 10).
- Every test has a one-line docstring and `-> None`, and checks exact values.
- Run `ruff format` on your files before finishing.

## Tests (about 10)
1. `slug("Fix the Roof!", "C-12")` is `"fix-the-roof-c-12"`.
2. Non-ASCII and punctuation become separators; runs collapse: `slug("Café — bills", "x1")`
   is `"caf-bills-x1"`.
3. A 200-character title is cut to 60 before the id part; no `--` or trailing `-` before it.
4. `slug("", "A")` is `"a"`; `slug("!!!", "")` is `"x"`; a result never starts with `.` or `-`.
5. `front_matter({"type": "task", "lead_days": 7, "due": None})` is
   `"---\ntype: task\nlead_days: 7\n---\n"`.
6. Values starting with `[`, `{`, `&`, `*`, `!`, `|`, `>`, `"`, `'` or `#`, or containing
   `": "` or `" #"`, are wrapped in double quotes (parametrize).
7. Newlines in a value become spaces; empty strings are left out.
8. Round trip, Hypothesis: for `values` from
   `st.dictionaries(st.sampled_from(["type", "area", "next_action", "repeat"]),
   st.text(max_size=80))`, `split_front_matter(front_matter(values) + "body")` either raises
   NoteError only when a cleaned value is longer than 500 characters, or returns exactly the
   cleaned non-empty values (cleaned = newlines/CR to spaces, then stripped). Use
   `st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=80)`.
