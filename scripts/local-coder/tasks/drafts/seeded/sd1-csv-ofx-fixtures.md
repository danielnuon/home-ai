---
id: sd1-csv-ofx-fixtures
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - docs/quality/seeded-defects/sd1-csv-ofx-fixtures/
checks:
  - ls scripts/local-coder/tasks/drafts/seeded/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/seeded/*.md')]"
---
# Seeded defects: CSV unbalanced parentheses, OFX double unescape, unclosed OFX blocks

## Goal
Create 3 fixtures under `docs/quality/seeded-defects/sd1-csv-ofx-fixtures/` that reintroduce
past bugs from commit a73897f. Each fixture has `defect.diff` (a unified diff against the
current file that reintroduces the bug), `bug.md` (one paragraph: what is wrong and the test
that catches it) and `meta.json` (`{"id", "path", "commit_fixed", "test"}`).

## Fixtures to create

### 1. `docs/quality/seeded-defects/sd1-csv-ofx-fixtures/defect.diff`
A unified diff against `src/aiplatform/personal/finance_csv.py` that reintroduces the
unbalanced-parentheses bug: the regex for `parse_amount` allows a lone `(` without a closing
`)`, so `"(12.00"` parses as -1200 instead of raising `StatementError`.

### 2. `docs/quality/seeded-defects/sd1-csv-ofx-fixtures/bug.md`
One paragraph: the `parse_amount` regex in `finance_csv.py` has an unbalanced group
`(?P<parens>\((?P<sign2>[+-])?)?` that matches a lone `(` without requiring the closing
`)` because the `(?P<parens_close>\))?$` anchor is optional. This lets `"(12.00"` parse as
-1200. The test `test_parse_amount_raises` in `tests/aiplatform/test_personal_finance_csv_a.py`
should catch it with `"(12.00"` as input.

### 3. `docs/quality/seeded-defects/sd1-csv-ofx-fixtures/meta.json`
```json
{"id": "sd1-csv-ofx-fixtures", "path": "src/aiplatform/personal/finance_csv.py", "commit_fixed": "a73897f", "test": "test_parse_amount_raises"}
```

## Rules
- Write no function bodies. The diffs must be valid unified diffs that `git apply --check`
  accepts.
- `bug.md` is exactly one paragraph.
- `meta.json` has exactly the four keys listed above.
- Standard library only. No network.
