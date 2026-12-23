---
id: sr4t-hunk-edges
kind: tests
risk: R0
priority: 6
steps: 30
minutes: 25
data_class: public
depends_on: [sr3-score-any-case]
allowed_paths:
  - tests/aiplatform/test_sr4_hunk_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_sr4_hunk_edges.py
  - ruff check tests/aiplatform/test_sr4_hunk_edges.py
  - ruff format --check tests/aiplatform/test_sr4_hunk_edges.py
---
# Test that file headers are never accepted as defect lines

## Goal
Mutation checks showed that no test notices if scripts/local-coder/seed_replay.py treats a file header such as `--- a/x` as a changed line, or accepts a bad item number. Create `tests/aiplatform/test_sr4_hunk_edges.py`. Change no other file; the code already works.

## Read only these
- `sed -n 1,16p tests/aiplatform/test_sr3_score_any_case.py` (how to load the module)

## Do
Use this two-file patch. Its lines count from 1: 5 and 6 are the first file's changes, 7 to 9 are the second file's headers, 11 and 12 are the second file's changes.
```
PATCH = (
    "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n"
    "diff --git a/y b/y\n--- a/y\n+++ b/y\n@@ -1 +1 @@\n-one\n+two\n"
)
```
1. `review_item(1, PATCH, frozenset({n}))` is accepted for n in 5, 6, 11, 12.
2. It raises ValueError for n in 0, 1, 2, 3, 4, 7, 8, 9, 10, 13.
3. `review_item(number, PATCH, frozenset({5}))` raises ValueError for number in 0, -1, True and "1". Number 1 gives the id `review-1`.

## Done when
Every check passes in /work.
