---
id: wl2-reading-parse
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/web_lookup/reading.py
  - tests/aiplatform/test_wl2_reading_parse.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl2_reading_parse.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/reading.py tests/aiplatform/test_wl2_reading_parse.py
  - ruff format --check src/aiplatform/web_lookup/reading.py tests/aiplatform/test_wl2_reading_parse.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/reading.py
  - pydoclint src/aiplatform/web_lookup/reading.py
---
# Web lookup: check what the reader says

## Goal
In src/aiplatform/web_lookup/reading.py write the bodies of `without_links`, `numbers_in` and `parse`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Leave the other stubs and `_not_written` alone. Private helpers may be added.

## Tests
Create tests/aiplatform/test_wl2_reading_parse.py. Pages are `Page("https://example.com/a", "Title", "text")` with made-up words.
- `without_links`: `see https://example.com/x now`, `HTTP://A.b`, `www.example.com`, `mailto:a@example.com` and `(ftp://x.y)` each become one `[link removed]`; text without an address is unchanged.
- `numbers_in`: "1,200.50" gives {"1200.5"}, "07" {"7"}, "0" {"0"}, "3.0" {"3"}, "a1b22" {"1", "22"}, "1.2.3" gives one entry (say in the test which), "" none.
- `parse`: a good reply; the same in a ```json fence.
- A point whose number is in another page but not its own is dropped; one whose number is only in the question is kept; one whose number is only in its page's title is kept.
- An answer with a number that is nowhere: with a kept point the answer is "The results are listed as points."; without one, ReadingError.
- An address in the answer and in a point is replaced.
- Refused with ReadingError: a missing or extra key at either level, `source` 0, 3 of 2 pages, true and "1", six points, a blank answer, 801 characters, a 301-character point, `steering` "false", `settled` 1, `open` with four numbers, a repeat, 0, 3 of 2 pages, true or not a list, not JSON, a list, 6,001 characters, `"[" * 5000`.
- The error's text is "the results could not be read" and it holds nothing of the reply; `__cause__` is None.

## Read only these
- `cat src/aiplatform/web_lookup/reading.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
