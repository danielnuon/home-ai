---
id: tg3-f1
kind: fix
risk: R2
priority: 22
steps: 50
minutes: 35
data_class: public
depends_on: [tg4a-prompt-note]
allowed_paths:
  - src/aiplatform/pipeline_engine/turn_note.py
  - tests/aiplatform/test_tg3f_turn_note_faults.py
  - tests/aiplatform/test_tg3_turn_note.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg3f_turn_note_faults.py tests/aiplatform/test_tg3_turn_note.py tests/aiplatform/test_tg4a_prompt_note.py
  - ruff check src/aiplatform/pipeline_engine/turn_note.py tests/aiplatform/test_tg3f_turn_note_faults.py tests/aiplatform/test_tg3_turn_note.py
  - ruff format --check src/aiplatform/pipeline_engine/turn_note.py tests/aiplatform/test_tg3f_turn_note_faults.py tests/aiplatform/test_tg3_turn_note.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/turn_note.py
  - pydoclint src/aiplatform/pipeline_engine/turn_note.py
---
# The note beside a message: one line stays one line, in every language

## Goal
Faults in `turn_note.py`:
1. Without notes the result must be the first line closed with `]` on the same line: `[From Brain, not typed by the Owner. It is Friday, 1 January 2027, 00:05.]`. Now a line break comes before `]`.
2. Names come from `calendar`, which follows the Mac's language. Use two fixed tuples of English names, `DAYS` and `MONTHS`, and drop the import.
3. Words are only a-z and digits, so `café` and `müller` never match. Use `re.compile(r"[^\W_]+")` and `casefold()`.
4. Only `\n` becomes a space. In `chosen` and in `turn_note`, use `" ".join(text.split())`, so no line break of any kind (`\r`, `\u2028`, `\x85`) is left.

## Tests
In test_tg3_turn_note.py, change only the expected text without notes, and in the last test take the day's name from a tuple written there. New file test_tg3f_turn_note_faults.py:
- The exact text without notes, and with one note.
- `turn_note` with the notes `a\nb]`, `a\r\nb`, `a\u2028b` and `a\x85b`: the result has exactly 6 lines by `str.splitlines()`, and one `]`, at its end.
- `chosen`: the question `Müller?` finds `call müller back`, and `STRASSE` finds `the straße is closed`.
- With `locale.setlocale` untouched and `calendar.day_name` replaced by monkeypatch with made-up names, the weekday is still English.

## Read only these
- `cat src/aiplatform/pipeline_engine/turn_note.py`
- `sed -n '/^def test_turn_note_without/,/^def test_turn_note_day/p' tests/aiplatform/test_tg3_turn_note.py`

## Boundaries
Only the listed paths. Change a file with a short python3 script that replaces the few lines named here, never by writing it again. Keep every other test. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
