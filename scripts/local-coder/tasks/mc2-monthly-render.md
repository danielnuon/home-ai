---
id: mc2-monthly-render
kind: fix
priority: 45
depends_on: [mc1b1-monthly-collect]
allowed_paths:
  - src/aiplatform/personal/monthly.py
  - tests/aiplatform/test_personal_monthly_render.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_monthly_render.py
  - ruff check src/aiplatform/personal/monthly.py tests/aiplatform/test_personal_monthly_render.py
  - ruff format --check src/aiplatform/personal/monthly.py tests/aiplatform/test_personal_monthly_render.py
  - mypy src/aiplatform/personal/monthly.py
---
# Monthly close: render

## Goal
`src/aiplatform/personal/monthly.py` (decision 233): implement `render` exactly as its
docstring says, and test it in a new file `tests/aiplatform/test_personal_monthly_render.py`.
`collect` is already written; do not change it.

## How to work
- Read only `render`, the dataclasses at the top of `monthly.py`, `Figure` and `BudgetLine` in
  `src/aiplatform/personal/figures.py`, `RentStatement` in `rent.py`, and `format_cents` in
  `src/aiplatform/personal/exposure.py`.
- Build `MonthlyClose` values directly in the tests (no database). A figure helper:

```python
def fig(cents: int, n: int = 1) -> Figure:
    sources = tuple(f"transactions:t{i}" for i in range(n)) if cents else ()
    return Figure(label="x", principal="me", cents=cents, formula="f", sources=sources)
```
- `render` is now the last stub: delete `_not_written` and the `NoReturn` import.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 9). Compare whole lines with `==` on `text.splitlines()`, never substrings.
1. Full close: the heading is exactly `# Monthly close, 2026-11, Mom`; the five `##` headings
   appear in order.
2. Missing statement line: `- Bank ••1234: no statement yet (last import 2026-10-02)`; with
   `last4` None, `- Bank: no statement yet (last import never)` (no bullets glyphs).
3. None missing: the line `All statements are in.`.
4. `uncategorized` 3 → `3 transactions need a category.`; 1 → `1 transaction needs a
   category.`; 0 → `Everything is categorized.`.
5. Budget table: header `| Category | Budget | Actual | Left |`, separator `| --- | --- | --- | --- |`,
   a row `| Food | $500.00 | $512.34 | -$12.34 |`; no lines → `No budget set.`.
6. Net worth: `$1,234.56 on 2026-11-30, from 2 accounts.`; one source → `from 1 account.`.
7. Rent line `- Lease L1: charged $3,000.00, paid $1,500.00, balance $1,500.00`; none →
   `No leases.`.
8. Output ends with exactly one newline.
9. A category named `| x |` is shown with its pipes escaped as `\|` so the table keeps its
   columns.

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T3 (test 9: markup in names), T6 (emoji institution shown).

## Do not
Change `collect`, `budgets_for`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
