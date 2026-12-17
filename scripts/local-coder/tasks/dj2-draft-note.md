---
id: dj2-draft-note
kind: feature
priority: 49
steps: 100
minutes: 40
data_class: public
depends_on: [dj1-build-messages]
allowed_paths:
  - src/aiplatform/jobs/draft_runner.py
  - tests/aiplatform/test_draft_runner.py
checks:
  - python -m pytest -q tests/aiplatform/test_draft_runner.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/draft_runner.py tests/aiplatform/test_draft_runner.py
  - ruff format --check src/aiplatform/jobs/draft_runner.py tests/aiplatform/test_draft_runner.py
  - mypy src/aiplatform/jobs/draft_runner.py
---
# Draft job runner: write `draft_name` and `render_draft`

## Goal
Write the bodies of `draft_name` and `render_draft` in `src/aiplatform/jobs/draft_runner.py`
exactly as their docstrings say. Append tests to `tests/aiplatform/test_draft_runner.py`
(keep the existing tests; its `_job` helper is at the top).

## Read only these
- `grep -n "def draft_name" -A40 src/aiplatform/jobs/draft_runner.py` (both contracts).
- `grep -n "def slug\|def front_matter" -A3 src/aiplatform/vault/migrate.py`:
  `slug(text, row_id) -> str` and `front_matter(values: Mapping[str, str | int | None]) -> str`.
- `sed -n 1,40p tests/aiplatform/test_draft_runner.py` (imports and helper).

## Rules
- Replace ONLY the `_ = (...)` and `_not_written("dj2-draft-note")` lines of the two
  functions. Do not touch other functions, docstrings, signatures or constants (pinned).
- Import `slug` and `front_matter` from `aiplatform.vault.migrate`.

## Tests to add (about 8, exact values; `today = date(2026, 12, 17)`)
1. `draft_name(_job(), today) == "2026-12-17-draft-roof-email-j1.md"`.
2. `render_draft(_job(), "Hello roofer.", today)` equals exactly
   `"---\ntype: note\nstatus: active\nupdated: 2026-12-17T00:00\n---\n\n# Roof email\n\nHello roofer.\n\nDrafted by Home admin · job j1 · draft\n"`.
3. An empty or whitespace answer gives the body line `"_The model gave no answer._"`.
4. An answer with a line `---` is written as `\---`; `parse_note` (from
   `aiplatform.vault.notes`) still reads the note with title "Roof email".
5. A title with a newline gives a one-line heading.
6. Hypothesis: for any answer text (`st.text(max_size=300)`), `parse_note(render_draft(...),
   rel="drafts/x.md", cls=DataClass.INTERNAL)` does not raise and has `type == "note"`.
Run `ruff format` on both files before finishing.
