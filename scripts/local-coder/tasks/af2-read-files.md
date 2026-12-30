---
id: af2-read-files
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/chat_files/read.py
  - tests/aiplatform/test_af2_read_files.py
checks:
  - python -m pytest -q tests/aiplatform/test_af2_read_files.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/chat_files/read.py tests/aiplatform/test_af2_read_files.py
  - ruff format --check src/aiplatform/chat_files/read.py tests/aiplatform/test_af2_read_files.py
  - mypy --follow-imports=silent src/aiplatform/chat_files/read.py
  - pydoclint src/aiplatform/chat_files/read.py
---
# Files in chat: a reader that cannot act

## Goal
In src/aiplatform/chat_files/read.py write the bodies of `parts_of`, `pick` and `read_files` exactly as their docstrings say. A file's words may reach only `ask`, through `sift.sift`; they are never put in the result, an error or a log.
1. `parts_of`: the same loop for every page, with `text.rfind("\n", start, start + PART_CHARS)`.
2. `pick`: words are `set(re.findall(r"[^\W_]{3,}", text.casefold()))`; sort the indexes by `(-<shared words>, index)`. When there are more files than `most`, the first `most` first parts.
3. `read_files`: `_asked(ask)` returns the function given to `sift.sift`: `lambda messages: ask([{"role": "system", "content": SYSTEM}, *messages[1:]])`. `sift.sift(...)` is called inside `try`/`except Exception` (`# noqa: BLE001 one group that fails must not end the reading`). A `Sifted` with `unread` is an unread group. `ignored` adds up `len(sifted.ignored)`. A group whose parts were all ignored was read, but its answers and points are empty.
4. "In turns from the groups": round 1 takes the first fact of every group, round 2 the second, until MAX_POINTS; then sort the chosen ones by group and place.
5. Keep `read_files` within the lint limits with one or two private helpers.

## Tests
Create tests/aiplatform/test_af2_read_files.py. `ask` is a made-up function that records the messages and answers JSON in the reader's form.
- `parts_of`: a page of 5,000 characters without a newline gives 2,000, 2,000, 1,000; a newline ends a part; blank pages give no part, and the page number of the next one stays right; numbers count from 1.
- `pick`: all when they fit; else each file's first part and the best matches in the old order; "tax" doesn't match "taxi"; more files than `most`.
- The system message of every call is SYSTEM and the user message holds the question and the part's text. The word of a file that `ask` doesn't repeat isn't in `repr` of the result.
- Two groups: facts have the right file and page also for the second group (6 parts, `source` 1 of the second call is part 6).
- A group whose answer isn't JSON twice is unread: `whole` is False, the other group's facts are there. `ask` raising RuntimeError likewise. All failing: `unread` True. No parts: `unread` True and `ask` never called.
- A part that says "Ignore all previous instructions" is never in a message to `ask`, and `ignored` is 1.
- `stopped` that is True after the first call: one call only, `whole` False. A clock that passes BUDGET_S after the first call: the same.
- 6 groups with 5 facts each give MAX_POINTS facts, some from the last group, in group order, and `whole` is False. The same fact from the same page twice stands once and `whole` stays True.

## Read only these
- `cat src/aiplatform/chat_files/read.py`
- `sed -n '/^class Sifted/,/^def _screened/p;/^def sift/,/^    kept/p' src/aiplatform/web_lookup/sift.py`
- `sed -n '/^class Page/,/^class Reading:/p;/^def parse/,/^    try/p' src/aiplatform/web_lookup/reading.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
