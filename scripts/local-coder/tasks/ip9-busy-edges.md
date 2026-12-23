---
id: ip9-busy-edges
kind: fix
risk: R1
priority: 11
steps: 40
minutes: 25
data_class: public
gates: [done:ip8-busy-after-failed-send]
allowed_paths:
  - src/aiplatform/ipc.py
  - tests/aiplatform/test_ip9_busy_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_ip9_busy_edges.py tests/aiplatform/test_ipc_busy_reply.py tests/aiplatform/test_ipc_wire_contract.py tests/aiplatform/test_ipc_limits.py
  - ruff check src/aiplatform/ipc.py tests/aiplatform/test_ip9_busy_edges.py
  - ruff format --check src/aiplatform/ipc.py tests/aiplatform/test_ip9_busy_edges.py
  - mypy --follow-imports=silent src/aiplatform/ipc.py
  - pydoclint src/aiplatform/ipc.py
---
# Socket client: keep the first error when the socket refuses to change mode

## Findings
In `_refused_busy` in src/aiplatform/ipc.py:
1. `sock.setblocking(False)` is outside the `try`. If it raises OSError, the caller gets that error in place of the original BrokenPipeError.
2. Two deliberate faults pass every test: taking out `sock.setblocking(False)`, and catching only BrokenPipeError in `call`.

## Goal
1. In `_refused_busy`, one `try` covers `setblocking` and the whole read loop; an OSError ends the read. The result is still `reply == _BUSY`.
2. In `call`, above the `except` line, add the comment `# Never send again: the request may already have had an effect.`
Change no docstring and nothing else.

## Tests
Create tests/aiplatform/test_ip9_busy_edges.py. Import `_fake_socket` from tests.aiplatform.test_ipc_busy_reply.
- `setblocking` raising OSError: `call` raises the original BrokenPipeError, and `recv` is not called.
- `setblocking` is called once, with False, before the first `recv` (check `mock.return_value.mock_calls`).
- `sendall` raising ConnectionResetError with the busy line waiting: `call` returns busy. With no line waiting: that same ConnectionResetError.
- `sendall` raising TimeoutError with the busy line waiting: TimeoutError, and `recv` is not called.

## Read only these
- `sed -n '/^def _refused_busy/,$p' src/aiplatform/ipc.py`
- `sed -n 1,24p tests/aiplatform/test_ipc_busy_reply.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_*contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
