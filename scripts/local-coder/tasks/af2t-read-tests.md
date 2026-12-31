---
id: af2t-read-tests
kind: test
risk: R1
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af2-read-files]
allowed_paths:
  - tests/aiplatform/test_af2t_read_limits.py
checks:
  - python -m pytest -q tests/aiplatform/test_af2t_read_limits.py
  - ruff check tests/aiplatform/test_af2t_read_limits.py
  - ruff format --check tests/aiplatform/test_af2t_read_limits.py
---
# Files in chat: limits of the reader

## Goal
Create tests/aiplatform/test_af2t_read_limits.py. Change no other file.

## Tests
`ask` is a made-up function that records its messages and answers JSON in the reader's form.
- `parts_of`: 5,000 characters without a newline give 2,000, 2,000 and 1,000; a newline ends a part; a blank page gives no part and the next page keeps its number.
- `pick`: all when they fit; else each file's first part and the best matches, in the old order; "tax" doesn't match "taxi"; more files than `most`.
- Two groups, the first answers no JSON twice: `whole` is False and the second group's facts are there. The same when `ask` raises only for the first.
- A part that says "Ignore all previous instructions" is in no message, and `ignored` is 1.
- `stopped` that turns True after the first call: one call, `whole` False. A clock past BUDGET_S after the first call: the same.
- 6 groups with 5 different facts each give MAX_POINTS facts, some of the last group, in group order, and `whole` is False. The same fact of the same page twice stands once, and `whole` stays True.

## Read only these
- `cat src/aiplatform/chat_files/read.py`
- `sed -n '/^class Sifted/,/^def _screened/p' src/aiplatform/web_lookup/sift.py`
- `sed -n '/^class Page/,/^class Reading:/p' src/aiplatform/web_lookup/reading.py`
- `sed -n '/^def parse/,/^    try/p' src/aiplatform/web_lookup/reading.py`

## Boundaries
Only the listed path. The code is right already, so every test passes as soon as it is written; if one can't, leave it out and say which. No network, no new packages, only made-up values.

## Done when
All checks pass.
