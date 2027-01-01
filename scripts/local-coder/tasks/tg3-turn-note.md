---
id: tg3-turn-note
kind: feature
risk: R1
priority: 22
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/pipeline_engine/turn_note.py
  - tests/aiplatform/test_tg3_turn_note.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg3_turn_note.py
  - ruff check src/aiplatform/pipeline_engine/turn_note.py tests/aiplatform/test_tg3_turn_note.py
  - ruff format --check src/aiplatform/pipeline_engine/turn_note.py tests/aiplatform/test_tg3_turn_note.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/turn_note.py
  - pydoclint src/aiplatform/pipeline_engine/turn_note.py
---
# The date and saved notes beside the Owner's message

## Goal
New file `src/aiplatform/pipeline_engine/turn_note.py` (spec v2 §22.5): two pure functions.
1. `NOTES_MAX = 8`, `CHARS_MAX = 2400`.
2. `chosen(items: Sequence[Mapping[str, Any]], question: str) -> list[str]`. An item has `text`, `status` and `pinned` (0 or 1); the order given is kept. Only items whose status is "active" count. Pinned ones come first; then those that share a word with the question. A word is a run of letters or digits, case-folded, of 4 or more characters. At most NOTES_MAX, and stop before the texts together pass CHARS_MAX characters. Line breaks in a text become spaces.
3. `turn_note(now: datetime, notes: Sequence[str]) -> str`. `now` must carry a time zone, else ValueError. The result:

```
[From Brain, not typed by the Owner. It is Thursday, 31 December 2026, 15:48.
The Owner asked you to remember:
- first note
- second note]
```
Without notes it is the first line alone, closed with `]`. Take the names of days and months from fixed tuples, not from `strftime`, which follows the Mac's language. In a note, `[` and `]` become `(` and `)`, so that it can't end the block.

## Tests (`tests/aiplatform/test_tg3_turn_note.py`)
- Both shapes above, exactly; 00:05 shows as `00:05`; day 1 as `1 January 2027`.
- A naive `now` is refused.
- Pinned first; a proposed and a superseded item never, also when pinned; a match ignores case ("Dentist?" finds "dentist"); "the" matches nothing; nine pinned give eight.
- Texts that together are exactly CHARS_MAX all stay; one character more drops the last.
- A note with a line break and `]` stays one line, and the block has exactly one `]`, at its end.
- `@given` dates from 2000 to 2100: the weekday equals `calendar.day_name[now.weekday()]`.

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins. Change an existing file with a short python3 script that replaces the few lines named here, never by writing it again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
