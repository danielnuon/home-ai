---
id: rq4-mock-requests
kind: feature
risk: R1
priority: 5
steps: 60
minutes: 40
data_class: public
depends_on: []
allowed_paths:
  - src/control_center/backends/mock/requests.py
  - tests/control_center/test_rq4_mock_requests.py
checks:
  - python -m pytest -q tests/control_center/test_rq4_mock_requests.py tests/aiplatform/test_pivot_contracts.py tests/control_center/test_page_fingerprints.py
  - ruff check src/control_center/backends/mock/requests.py tests/control_center/test_rq4_mock_requests.py
  - ruff format --check src/control_center/backends/mock/requests.py tests/control_center/test_rq4_mock_requests.py
  - mypy --follow-imports=silent src/control_center/backends/mock/requests.py
  - pydoclint src/control_center/backends/mock/requests.py
---
# Factory requests: `MockRequests`

## Goal
In src/control_center/backends/mock/requests.py fill `self._requests` in `__init__` with the three made-up requests and write `get`, `approve` and `cancel`, exactly as the class docstring says; the error words are in the docstring of `FileRequests`. `overview` is already written. Change stored values with `model_copy(update=...)`. Update the `__init__` docstring's one line to "Start with the three made-up requests." (it is not pinned).

## Tests
Create tests/control_center/test_rq4_mock_requests.py:
- overview: available, three rows in the order a, b, c with the documented states, notes and title.
- get("idea-mock-a") holds MOCK_REQUIREMENTS and its SHA-256; an unknown id raises NotFoundError("No such request.").
- approve of a with its digest gives state "planning" and the note "splitting the work"; a second approve raises ConflictError; a wrong digest and approving b raise ConflictError and change nothing.
- cancel of a and b gives "cancelled" with a blank note; cancel of c, and of a twice, raises ConflictError.
- Two MockRequests don't share state.

## Read only these
- `cat src/control_center/backends/mock/requests.py`
- `cat src/control_center/contract/requests.py`
- `sed -n '/^class FileRequests/,/    def __init__/p' src/control_center/backends/requests.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
