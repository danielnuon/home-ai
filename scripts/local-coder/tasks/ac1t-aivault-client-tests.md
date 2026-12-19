---
id: ac1t-aivault-client-tests
kind: test
priority: 29
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_aivault_client.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_client.py
  - ruff check tests/aiplatform/test_aivault_client.py
  - ruff format --check tests/aiplatform/test_aivault_client.py
---
# Vault service client: tests for AivaultClient and AivaultDraftWriter

## Goal
The bodies of `AivaultClient._call` and `AivaultDraftWriter.write_draft` in
`src/aiplatform/aivault/client.py` are written and merged. Write only the tests, in a new file
`tests/aiplatform/test_aivault_client.py`. Do not edit any other file.

## Read only these
- `sed -n 30,115p src/aiplatform/aivault/client.py`
- `grep -n "^def call" -A10 src/aiplatform/ipc.py`
- `grep -n "class JsonLineServer" -A12 src/aiplatform/ipc.py`

## Tests to write
Serve a handler on a real socket: `server = JsonLineServer(path, handler, mode=0o600)`, start
`threading.Thread(target=server.serve_forever, daemon=True)`, and in a fixture `yield`, then
`server.shutdown(); server.server_close()`. Put the socket in `tempfile.mkdtemp(prefix="ac")`
(short path: Unix sockets have a length limit). The handler records each request it gets.
1. `read(DataClass.INTERNAL, "notes/a.md")` sends `{"op": "job.read", "cls": "internal", "rel": "notes/a.md"}`
   and returns the answer without `ok`.
2. `list`, `search` and `draft` send their ops and fields (`folder`; `query`, `limit`; `name`, `text`).
3. `cls` is sent as `"public"`, `"internal"`, `"restricted"` for the three classes.
4. An answer `{"ok": False, "error": "step_up_required", "message": "m"}` raises `VaultCallError`
   with `code == "step_up_required"` and `message == "m"`.
5. An answer with `"ok": "yes"` (not `True`) raises `VaultCallError`.
6. A socket path that does not exist raises `VaultCallError` with `code == "unavailable"`.
7. `AivaultDraftWriter(client).write_draft(DataClass.INTERNAL, "x.md", "t")` returns the
   answer's `rel`.
8. A refusal from `draft` propagates out of `write_draft` as `VaultCallError`.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
