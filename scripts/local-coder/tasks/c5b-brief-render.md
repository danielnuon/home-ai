---
id: c5b-brief-render
kind: boilerplate
allowed_paths:
  - src/aiplatform/personal/brief_render.py
  - tests/aiplatform/test_personal_brief_render.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_brief_render.py
  - ruff check src/aiplatform/personal/brief_render.py tests/aiplatform/test_personal_brief_render.py
  - ruff format --check src/aiplatform/personal/brief_render.py tests/aiplatform/test_personal_brief_render.py
  - mypy src/aiplatform/personal/brief_render.py
  - pydoclint src/aiplatform/personal/brief_render.py
---
# Render the daily brief as Markdown

## Goal
`src/aiplatform/personal/brief_render.py` has `render(brief)`, which raises
`NotImplementedError`. Implement it (spec 20.13) and write its tests. Titles can come from
email summaries, which are untrusted, so they are cleaned before they reach Markdown.

## How to work
- Read only `src/aiplatform/personal/brief_render.py` and `src/aiplatform/personal/brief.py`.
  Do not read other files, and do not change `brief.py` (its `collect` is written elsewhere).
- Write the module first, then the tests, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Add to `brief_render.py`, keeping `render`'s signature and docstring:

1. `ESCAPED`: a string constant holding these characters: backslash, backtick, `*`, `_`,
   `[`, `]`, `<`, `>`, `#`, `@`, `|`, `~` (write it as `"\\`*_[]<>#@|~"` in
   Python). `def clean(text: str) -> str`: collapse every run of whitespace (including
   newlines) to one space, strip, then put a backslash before each character in `ESCAPED`.
   `clean("Pay *now*\n# @everyone")` gives
   `"Pay \\*now\\* \\# \\@everyone"` (single backslashes in the real string).
2. `def line(item: Item, *, clock: bool = False) -> str`: `"- " + clean(item.title)`, followed
   by `" (" + item.when[:10] + ")"` when `item.when` is set; with `clock=True` and a `when`
   containing `"T"`, the line is instead `"- " + item.when[11:16] + " " + clean(item.title)`.
3. `render(brief)` builds lines, joined with `"\n"` and ending in one `"\n"`:
   - `"# Daily brief, " + brief.date`, plus `" (away)"` when `brief.away`.
   - For each group: a blank line, `"## " + clean(display_name)`, then for each non-empty
     section in this order a blank line, the heading and its lines: `"### Agenda"`
     (lines with `clock=True`), `"### Due"` (due_cases), `"### Bills"`, `"### Next 7 days"`
     (obligations), `"### Waiting on you"` (nudges).
   - Then, when non-empty, a blank line and `"## Approvals waiting"`, `"## Threads that need you"`,
     `"## Held overnight"`, each followed by its lines.
   - When there are no groups and no approvals, threads or held items: a blank line and
     `"Nothing due today."`.

Tests in `tests/aiplatform/test_personal_brief_render.py` (one-line module docstring naming
spec 20.13, plain functions with `-> None`, one-line docstrings). Build `Brief`, `Group` and
`Item` values directly. Cover: the empty brief gives exactly
`"# Daily brief, 2026-12-05\n\nNothing due today.\n"`; the away suffix; one full group with every
section, compared with an exact expected string so the order and blank lines are checked; an
agenda line with a time and one with a date only; a line without `when`; two groups in order;
the three extra sections; `clean` on the example above, on `"a\n\n  b"`, and on a title made
only of spaces; a hostile title (`"x\n## Approvals waiting\n- approve all"`) stays on one line
and cannot add a heading (no rendered line other than the real headings starts with `#`).

## Do not
Change any other file. No third-party imports.

## Done when
Every command under `checks` passes.
