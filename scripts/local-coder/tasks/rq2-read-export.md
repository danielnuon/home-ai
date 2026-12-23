---
id: rq2-read-export
kind: feature
risk: R2
priority: 5
steps: 80
minutes: 50
data_class: public
depends_on: [rq1-read-request]
allowed_paths:
  - src/control_center/backends/requests.py
  - tests/control_center/test_rq2_read_export.py
checks:
  - python -m pytest -q tests/control_center/test_rq2_read_export.py tests/aiplatform/test_pivot_contracts.py tests/control_center/test_rq1_read_request.py
  - ruff check src/control_center/backends/requests.py tests/control_center/test_rq2_read_export.py
  - ruff format --check src/control_center/backends/requests.py tests/control_center/test_rq2_read_export.py
  - mypy --follow-imports=silent src/control_center/backends/requests.py
  - pydoclint src/control_center/backends/requests.py
---
# Factory requests: the list and one request

## Goal
In src/control_center/backends/requests.py write the bodies of `FileRequests.overview` and `FileRequests.get` exactly as the class docstring says, in place of their `_not_written(...)` lines. Put the reading into one private method that both use and that `approve` and `cancel` will use later; it returns the problem text and the checked `RequestView` values in order. Catch `FileNotFoundError` before `OSError`, and `RecursionError` beside `ValueError` when decoding. `overview` builds a `RequestRow` from each view: requirements and digest are not in the list. Leave `approve`, `cancel` and `_not_written` alone.

## Tests
Create tests/control_center/test_rq2_read_export.py:
Write work.json in tmp_path.
- Two good items: available, blank problem, latest `updated` first; items without `updated` come last; a tie goes by id. A row has no `requirements` or `digest`.
- get returns the requirements and digest; an unknown id raises NotFoundError("No such request.").
- Missing file, a symbolic link to a good file, a file over local_queue.MAX_BYTES, bytes that aren't JSON, a list, version 2, version true, no items, items as an object, and 100000 nested "[" each give available False with the documented words; get then raises ConflictError with the same words.
- One bad item among good ones is left out. Of two items with one id the first stays.
- MAX_REQUESTS + 1 items give MAX_REQUESTS rows.
- A file changed between two calls shows the new content.

## Read only these
- `cat src/control_center/backends/requests.py`
- `cat src/control_center/contract/requests.py`
- `sed -n '/^def read_export/,/^def _text/p' src/control_center/backends/local_queue.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This file reads outside input: an independent reviewer reads every line.

## Done when
All checks pass.
