---
id: ip8-busy-after-failed-send
kind: fix
risk: R1
priority: 10
steps: 60
minutes: 35
data_class: public
depends_on: [ip4t-complete-busy]
allowed_paths:
  - src/aiplatform/ipc.py
checks:
  - python -m pytest -q tests/aiplatform/test_ipc_busy_reply.py tests/aiplatform/test_aivault_client.py tests/aiplatform/test_aivault_main.py
  - ruff check src/aiplatform/ipc.py
  - ruff format --check src/aiplatform/ipc.py
  - mypy --follow-imports=silent src/aiplatform/ipc.py
  - pydoclint src/aiplatform/ipc.py
---
# Socket client: return "busy" when the service answered before the request was sent

## Finding
A daemon at its connection cap writes `{"ok":false,"error":"busy"}` and closes. If it closes before the client has sent its request, `sock.sendall` in `aiplatform.ipc.call` raises BrokenPipeError and the caller never sees "busy". The tests in tests/aiplatform/test_ipc_busy_reply.py show it and fail today. Do not edit them.

## Goal
Change only `call` in src/aiplatform/ipc.py, and add one private helper and one constant beside it.

- `_BUSY = b'{"ok":false,"error":"busy"}\n'` is the exact line `_Connection.handle` sends.
- Wrap only the `sendall` line: on `BrokenPipeError` or `ConnectionResetError`, if `_refused_busy(sock)` is true, return `{"ok": False, "error": "busy"}`. Otherwise `raise` the original exception, unchanged. TimeoutError and every other error propagate as they do now, with no read.
- `_refused_busy(sock: socket.socket) -> bool` never waits and never sends:
  1. `sock.setblocking(False)`.
  2. While `reply` does not end with a newline and `len(reply) <= len(_BUSY)`: `chunk = sock.recv(len(_BUSY) + 1 - len(reply))`; an empty chunk ends the loop, otherwise add it to `reply`.
  3. An `OSError` (BlockingIOError included) from `setblocking` or `recv` ends the read.
  4. Return `reply == _BUSY`.
- Never retry the connection or the send: a request may have side effects. A comment says so.
- Add to `call`'s docstring, before `Args:`: "A service at its connection cap may answer `busy` and close before the request is sent; that answer is returned, and the request is never sent twice."

## Read only these
- `sed -n '/^def call(/,$p' src/aiplatform/ipc.py`
- `sed -n '/^class _Connection/,/^class JsonLineServer/p' src/aiplatform/ipc.py`
- `cat tests/aiplatform/test_ipc_busy_reply.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
