---
id: sd3-recurrence-december
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - docs/quality/seeded-defects/sd3-recurrence-december/
checks:
  - ls scripts/local-coder/tasks/drafts/seeded/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/seeded/*.md')]"
---
# Seeded defects: recurrence gives December 28 days

## Goal
Create 3 fixtures under `docs/quality/seeded-defects/sd3-recurrence-december/` that reintroduce
the bug from commit 36a8c4f where MONTHLY recurrence from January 31 gives December 28 instead
of December 31.

## Fixtures to create

### 1. `docs/quality/seeded-defects/sd3-recurrence-december/defect.diff`
A unified diff against `src/aiplatform/personal/recurrence.py` that reintroduces the
December bug: the `_candidate` function for MONTHLY recurrence uses `start.day` as the
target day but clamps it with `_safe_day` which returns the last day of the month.
When starting from January 31 and going to December, the target day is 31, but
`_safe_day(2026, 12, 31)` returns 31 correctly. The bug is that the month calculation
uses `months = start.month - 1 + k * rule.interval` which wraps incorrectly at year
boundaries, causing December to be computed as month 12 but with the wrong year offset.

### 2. `docs/quality/seeded-defects/sd3-recurrence-december/bug.md`
One paragraph: the MONTHLY recurrence in `recurrence.py` computes the target month as
`months % 12 + 1` where `months = start.month - 1 + k * rule.interval`. When
`start.month` is 1 (January) and `k` advances past December, the modulo arithmetic
can produce month 12 (December) but with a year that is one off, causing the result
to land on December 28 instead of December 31 due to a leap-year edge case in the
year calculation.

### 3. `docs/quality/seeded-defects/sd3-recurrence-december/meta.json`
```json
{"id": "sd3-recurrence-december", "path": "src/aiplatform/personal/recurrence.py", "commit_fixed": "36a8c4f", "test": "test_d2_monthly_day_drift"}
```

## Rules
- Write no function bodies. The diffs must be valid unified diffs that `git apply --check`
  accepts.
- `bug.md` is exactly one paragraph.
- `meta.json` has exactly the four keys listed above.
- Standard library only. No network.
