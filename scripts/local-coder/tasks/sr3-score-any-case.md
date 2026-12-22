---
id: sr3-score-any-case
kind: fix
risk: R1
priority: 6
steps: 45
minutes: 30
data_class: public
depends_on: [sr2-blind-suite]
allowed_paths:
  - scripts/local-coder/seed_replay.py
  - tests/aiplatform/test_sr3_score_any_case.py
checks:
  - python -m pytest -q tests/aiplatform/test_sr1_blind_diff.py tests/aiplatform/test_sr2_blind_suite.py tests/aiplatform/test_sr3_score_any_case.py
  - ruff check scripts/local-coder/seed_replay.py tests/aiplatform/test_sr3_score_any_case.py
  - ruff format --check scripts/local-coder/seed_replay.py tests/aiplatform/test_sr3_score_any_case.py
---
# Score a reviewer's answer however it capitalizes "line"

## Goal
scripts/local-coder/seed_replay.py measures how many seeded defects a reviewer catches. Three defects make that number wrong:
- An answer of `Line 5` or `**Line 5**` scores 0.0, because only lowercase `line` matches.
- `baseline 9` counts as naming line 9.
- A changed line after `\ No newline at end of file` is refused as a target, because that marker ends the hunk.
A fixture id of only spaces is also accepted.

## Read only these
- `sed -n 18,35p scripts/local-coder/seed_replay.py`
- `grep -n "finditer\|if not fixture_id" scripts/local-coder/seed_replay.py`

## Do
1. In the scorer use `re.finditer(r"\bline (\d+)", output, re.IGNORECASE)`.
2. In `_valid_source_lines`, a line starting with a backslash inside a hunk is skipped: it is not a source line and it does not end the hunk.
3. In `review_suite`, refuse a fixture id that is empty after `strip()`.
4. Create tests/aiplatform/test_sr3_score_any_case.py. Load the module as test_sr1_blind_diff.py does. Use this patch, whose changed lines are 5 and 7:
   `"diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n\\ No newline at end of file\n+new\n"`
   Tests: target 7 is accepted; target 6 raises ValueError; with target 5, the answers `line 5`, `Line 5`, `**Line 5**` and `LINE 5` each score 1.0; `Line 5, not the baseline 9` scores 1.0; `Line 5 and line 7` scores 0.75; `baseline 5` scores 0.0; a fixture id of `"  "` raises ValueError.

## Done when
Every check passes in /work.
