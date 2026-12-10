---
id: w2-weekly-render
kind: boilerplate
priority: 31
depends_on: [w1-weekly-collect]
allowed_paths:
  - src/aiplatform/personal/weekly.py
  - tests/aiplatform/test_personal_weekly.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_weekly.py
  - ruff check src/aiplatform/personal/weekly.py tests/aiplatform/test_personal_weekly.py
  - ruff format --check src/aiplatform/personal/weekly.py tests/aiplatform/test_personal_weekly.py
  - mypy src/aiplatform/personal/weekly.py
---
# Render the weekly review and its one-line summary

## Goal
`src/aiplatform/personal/weekly.py` (spec 20.13) collects the weekly review; `render_weekly`
and `weekly_summary` still have the body `_not_written()`. Implement both from their
docstrings, then delete the `_not_written` function (nothing else uses it by then) and the
`NoReturn` import, and add their tests to the existing test file.

## How to work
- Read `render_weekly`, `weekly_summary`, `SECTIONS` and `WeeklyReview` in `weekly.py`, the
  functions `clean` and `line` in `src/aiplatform/personal/brief_render.py`, and the existing
  `tests/aiplatform/test_personal_weekly.py`. Nothing else.
- Import `clean` and `line` from `aiplatform.personal.brief_render`; do not copy them.
- About 8 short tests, appended to the test file. Build `WeeklyReview` values directly; no
  database is needed.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Cover:
- An empty review renders exactly:
  `"# Weekly review, 2026-12-13\n\n## Stale cases\nNothing.\n\n## Upcoming renewals\nNothing.\n\n## Open leads\nNothing.\n\n## Rules to confirm\nNothing.\n\n## Budget\nBudget status is not built yet (spec 20.9).\n"`
  (`clean` escapes nothing in that budget line).
- A review with one stale case `Item("Fix roof", "2026-11-20T09:00:00Z", "c1")` shows the line
  `"- Fix roof (2026-11-20)"` under `## Stale cases`, and the other sections still say
  `Nothing.`
- Section order follows `SECTIONS`: the index of `"## Stale cases"` is less than that of
  `"## Upcoming renewals"`, then `"## Open leads"`, `"## Rules to confirm"`, `"## Budget"`.
- Markdown in titles is escaped: a lead named `"*VIP* lead"` renders as `"- \*VIP\* lead"`.
- The text ends with exactly one newline.
- `weekly_summary`: empty gives `"0 stale cases, 0 renewals, 0 leads, 0 rules to confirm"`;
  one of each gives `"1 stale case, 1 renewal, 1 lead, 1 rule to confirm"`; two stale cases and
  three rules give `"2 stale cases, 0 renewals, 0 leads, 3 rules to confirm"`.

## Do not
Change the four query functions, `collect_weekly`, any signature or docstring, or the existing
tests.

## Done when
Every command under `checks` passes.
