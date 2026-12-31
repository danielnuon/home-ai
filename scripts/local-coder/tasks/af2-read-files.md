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
Write the bodies of `parts_of`, `pick` and `read_files` exactly as their docstrings say. A file's words go only to `ask`, through `sift.sift`.
- `parts_of`: a loop with `text.rfind("\n", start, start + PART_CHARS)`.
- `pick`: words are `set(re.findall(r"[^\W_]{3,}", text.casefold()))`; sort by `(-shared, index)`. With more files than `most`, the first `most` first parts.
- `read_files`: give `sift.sift` the function `lambda messages: ask([{"role": "system", "content": SYSTEM}, *messages[1:]])`, inside `try`/`except Exception` (`# noqa: BLE001 one failed group must not end the reading`). A `Sifted` with `unread` is an unread group; `ignored` adds up `len(sifted.ignored)`. Taking turns: the first fact of every group, then the second, until MAX_POINTS; then sort by group and place. Use private helpers for the lint limits.

## Tests
Create tests/aiplatform/test_af2_read_files.py. `ask` is a made-up function that records its messages and answers JSON in the reader's form (see `parse` in reading.py).
- Six short pages: two calls, and a point with source 1 of the second call stands under page 6.
- The system message is SYSTEM. A word of a file that `ask` doesn't repeat isn't in `repr` of the result.
- `ask` that always raises: `unread` is True. No files: the same, and no call.

## Read only these
- `cat src/aiplatform/chat_files/read.py`
- `sed -n '/^class Sifted/,/^def _screened/p' src/aiplatform/web_lookup/sift.py`
- `sed -n '/^class Page/,/^class Reading:/p' src/aiplatform/web_lookup/reading.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
