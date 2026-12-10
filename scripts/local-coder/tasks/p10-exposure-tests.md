---
id: p10-exposure-tests
kind: fix
priority: 30
max_attempts: 2
allowed_paths:
  - tests/aiplatform/test_personal_exposure.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_exposure.py
  - ruff check tests/aiplatform/test_personal_exposure.py
  - ruff format --check tests/aiplatform/test_personal_exposure.py
---
# Test what Discord may show at each detail level

## Goal
`src/aiplatform/personal/exposure.py` (spec 7.9, 25.2 "Exposure", decision 232) is written.
Write tests for it in a new file `tests/aiplatform/test_personal_exposure.py`. Only the test
file changes.

## How to work
- Read only `exposure.py` (about 140 lines).
- Use distinctive titles in tests (`"Zebra Water Bill"`) so a substring check is meaningful.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 12):
1. `format_cents`: 0→`"$0.00"`, 5→`"$0.05"`, 123456→`"$1,234.56"`, -500→`"-$5.00"`,
   100000000→`"$1,000,000.00"`.
2. `level_for`: a set level wins; unset restricted domains (each of the five) default to
   `"summary"`; unset `"home"` defaults to `"full"`.
3. `render_item` at `full`: title, principal, amount and due all appear; without amount or due,
   no stray commas.
4. At `summary`: kind capitalized (`"approval"` → `"Approval"`, `"work_item"` →
   `"Work item"`), number, domain label and principal appear; the title and the formatted
   amount do not.
5. At `counts`: None.
6. `render_digest`: mixed domains keep item order for full/summary lines; counts lines come
   after, one per domain in name order, `"Finance: 1 item"` and `"Rental: 2 items"`.
7. Lowering a level changes the output at once: the same items rendered with
   `{"finance": "full"}`, then `{"finance": "summary"}`, then `{"finance": "counts"}` show
   the title, then not the title, then only a count line.
8. Default: a finance item with no level set never shows its title or amount.
9. Hypothesis (`max_examples=300`): for any title from
   `st.text(alphabet=st.characters(whitelist_categories=("Lu", "Ll")), min_size=12, max_size=40)`
   and any amount `st.integers(1, 10**9)`, in a restricted domain at `summary` or `counts`,
   neither the title nor `format_cents(amount)` appears in any line of `render_digest`.
10. Hypothesis: at `full` the title always appears.

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T6 (emoji title at full is shown as is), T3 (a title
  containing Discord markup `"@everyone"` is not shown at summary).

## Do not
Change any file other than the test file.

## Done when
Every command under `checks` passes.
