---
id: ac1-aivault-client
kind: feature
priority: 30
steps: 140
minutes: 60
data_class: public
allowed_paths:
  - src/aiplatform/aivault/client.py
  - tests/aiplatform/test_aivault_client.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_client.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/client.py tests/aiplatform/test_aivault_client.py
  - ruff format --check src/aiplatform/aivault/client.py tests/aiplatform/test_aivault_client.py
  - mypy src/aiplatform/aivault/client.py
---
# Vault service client: write `AivaultClient._call` and `AivaultDraftWriter.write_draft`

## Goal
Fill in the two bodies in `src/aiplatform/aivault/client.py` exactly as the class docstrings
say. Then delete the `_not_written` function, the `NoReturn` import and the `_ = (...)` lines.
Create `tests/aiplatform/test_aivault_client.py` with about 8 tests.

## Read only these
- `cat src/aiplatform/aivault/client.py` (about 110 lines).
- `grep -n "^def call" -A28 src/aiplatform/ipc.py` (the socket call you use).
- `grep -n "class JsonLineServer" -A30 src/aiplatform/ipc.py` (for the test server).

## Rules
- Do not change docstrings, signatures, constants or the module docstring. They are pinned.
- `_call`: `answer = call(self.path, {"op": op, "cls": CLASS_NAMES[cls], **fields}, timeout=TIMEOUT_S)`
  with `from aiplatform.ipc import call`. Catch `(OSError, ValueError)` around the call only
  (`ConnectionError` is an `OSError`) and raise
  `VaultCallError("unavailable", "The vault service isn't answering.") from exc`.
  If `answer.get("ok") is not True`, raise
  `VaultCallError(str(answer.get("error")), str(answer.get("message", "")))`.
  Otherwise return `{k: v for k, v in answer.items() if k != "ok"}`.
- `write_draft`: `return str(self.client.draft(cls, name, text)["rel"])`.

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
