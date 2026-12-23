---
id: fc1a-filed-text
kind: feature
risk: R2
priority: 9
steps: 50
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/aivault/filing.py
  - tests/aiplatform/test_fc1a_filed_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_fc1a_filed_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/filing.py tests/aiplatform/test_fc1a_filed_text.py
  - ruff format --check src/aiplatform/aivault/filing.py tests/aiplatform/test_fc1a_filed_text.py
  - mypy --follow-imports=silent src/aiplatform/aivault/filing.py
  - pydoclint src/aiplatform/aivault/filing.py
---
# Filing a capture: the note's new text

## Goal
In src/aiplatform/aivault/filing.py write the body of `filed_text`, exactly as its docstring says. Delete only its `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. Leave `filing_edits` and `_not_written` alone.

How: change `\r\n` first, call `notes.split_front_matter` on the text to check it, then split on `"\n"`. The first line is front matter when `line.rstrip(" ") == "---"`; it ends at the next line that is exactly `---`. Check the finished text with `notes.parse_note(result, rel="notes/x.md", cls=DataClass.INTERNAL)`, compare its type, area, status and due with what was asked, and turn a `notes.NoteError` or a difference into the last `FilingError` in the docstring, `from None`. Import with `from aiplatform.vault import notes`.

## Tests
Create tests/aiplatform/test_fc1a_filed_text.py.
- A capture like Brain writes (`type`, `area`, `updated`, a heading, text) filed as a task with a due date: the exact full result.
- Filed as a note: no `status` and no `due` line. Filed as a project without a date: `status: active`, no `due`.
- `tags:` with two `  - item` lines and an `aliases: x` line stay, in order; an old `status: done` and `due:` line are gone.
- Text without front matter keeps every character of its body, also when the body has a `---` line.
- `\r\n` input gives a result without `\r`.
- Refused, each with its exact sentence: kind `idea`; a note with a due date; the dates `2026-02-30`, `2026-2-1`, `20260201`, `2026-W05-7` and `tomorrow`; front matter with no closing line; `tags:`, then `area: x`, then `  - y` (it must not become a tag); a text one byte over `notes.MAX_NOTE_BYTES` after filing.
- No message holds the word `secret-sentinel` when the note does, and `error.__cause__` is None.

## Read only these
- `sed -n 1,95p src/aiplatform/aivault/filing.py`
- `sed -n '/^def split_front_matter/,/^def _front_line/p' src/aiplatform/vault/notes.py`
- `grep -n 'def parse_note' -A40 src/aiplatform/vault/notes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
