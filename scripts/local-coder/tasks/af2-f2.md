---
id: af2-f2
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af2-f1]
allowed_paths:
  - src/aiplatform/chat_files/read.py
  - tests/aiplatform/test_af2g_whole_faults.py
checks:
  - python -m pytest -q tests/aiplatform/test_af2g_whole_faults.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_af2_read_files.py tests/aiplatform/test_af2f_pick_faults.py
  - ruff check src/aiplatform/chat_files/read.py tests/aiplatform/test_af2g_whole_faults.py
  - ruff format --check src/aiplatform/chat_files/read.py tests/aiplatform/test_af2g_whole_faults.py
  - mypy --follow-imports=silent src/aiplatform/chat_files/read.py
  - pydoclint src/aiplatform/chat_files/read.py
---
# Files in chat: when a reading is whole

## Goal
`read_files` in `read.py` says a file was read whole when it wasn't. Fix it as its docstring says:
1. A group that never started (Stop or BUDGET_S) makes `whole` False: compare how many groups were sifted with how many there are. With none sifted, return `FileReading(unread=True, whole=False)`.
2. Two facts of one file and page are the same when `" ".join(text.casefold().split())` is the same; the first stands. Drop repeats **before** counting to MAX_POINTS, so a repeat takes no place.
3. `whole` is False only when a fact or an answer was really left out by a limit, not when there are exactly MAX_POINTS or MAX_ANSWERS. A dropped repeat leaves `whole` as it is.
4. The facts kept are put in the order of the groups and, within one, in the reader's order. Don't sort by file and page: keep each fact with `(group, place)` and sort by that.
Simplest: gather all facts by turns without a limit, drop repeats, note whether more than MAX_POINTS are left, cut, sort.

## Tests
Create tests/aiplatform/test_af2g_whole_faults.py. `ask` is a made-up function that answers JSON as in tests/aiplatform/test_af2_read_files.py. One group is GROUP parts; a short page is one part. Pass `groups=9`.
- `stopped` always True: no call, `unread` True, `whole` False.
- 12 pages, `stopped` True from the second look on: one call, `whole` False. The same with a clock past BUDGET_S after the first call.
- "Fact  One" and "fact one" from the same page: one fact, "Fact  One", `whole` True. The same words from two pages: two facts.
- 3 groups with 5 different facts each: 15 facts, `whole` True. 4 groups: 15 facts, some from the fourth, in group order, `whole` False.
- 3 groups with 3 different answers: `whole` True; 4 with 4: three answers, `whole` False.
- One group whose first fact has source 2 and second has source 1: the facts keep that order.

## Read only these
- `sed -n '/start_time = clock/,$p' src/aiplatform/chat_files/read.py`
- `sed -n '1,45p' tests/aiplatform/test_af2_read_files.py`

## Boundaries
Only the two listed paths. Change nothing the goal doesn't name; keep every docstring. No network, no new packages, only made-up values.

## Done when
All checks pass.
