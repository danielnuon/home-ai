---
id: rq1-read-request
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: []
allowed_paths:
  - src/control_center/backends/requests.py
  - tests/control_center/test_rq1_read_request.py
checks:
  - python -m pytest -q tests/control_center/test_rq1_read_request.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/requests.py tests/control_center/test_rq1_read_request.py
  - ruff format --check src/control_center/backends/requests.py tests/control_center/test_rq1_read_request.py
  - mypy --follow-imports=silent src/control_center/backends/requests.py
  - pydoclint src/control_center/backends/requests.py
---
# Factory requests: read one exported item

## Goal
In src/control_center/backends/requests.py write the body of `read_request` exactly as its docstring says; delete its `_ = raw` and `_not_written(...)` lines. Import modules, not names: `from control_center.backends import local_queue, outbox`, then `local_queue._text`, `local_queue._when` and `outbox.ID_PATTERN` (keep the existing `Outbox` import). Get the allowed states with `get_args(RequestState)`. Compare the texts before hashing: a text with a lone surrogate can't be encoded. Leave the class and `_not_written` alone.

## Tests
Create tests/control_center/test_rq1_read_request.py:
Build a good item with a made-up requirements text and its real SHA-256.
- The good item gives every field, `updated` as an aware datetime and the title without "# ".
- None for: a list, None, a missing id, id 7, "Bad", "a" * 41, "abc\n", "../x", a missing state, state "none", state ["merged"].
- Each `RequestState` is accepted.
- digest becomes "" while the text still shows when: the digest is wrong by one digit, is upper case or missing; the text holds U+202E, a NUL, a no-break space or a lone surrogate; the text is REQUIREMENTS_CAP + 1 characters long.
- Exactly REQUIREMENTS_CAP characters keeps its digest.
- Blank requirements ("" or spaces) with their true digest give digest "".
- requirements, note and digest given as numbers count as "".
- A note of 400 characters is cut to NOTE_CAP; a title of 200 to TITLE_CAP; a first line "## Problem" gives title "".
- `updated` "nonsense" gives None and the item is kept.

## Read only these
- `cat src/control_center/backends/requests.py`
- `cat src/control_center/contract/requests.py`
- `sed -n '/^def _text/,/^def _int/p' src/control_center/backends/local_queue.py`
- `grep -n 'ID_PATTERN' src/control_center/backends/outbox.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This file reads outside input: an independent reviewer reads every line.

## Done when
All checks pass.
