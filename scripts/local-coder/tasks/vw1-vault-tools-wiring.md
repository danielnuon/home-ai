---
id: vw1-vault-tools-wiring
kind: feature
priority: 30
steps: 90
minutes: 40
data_class: public
gates: [done:vt1-vault-tools, done:ac1-aivault-client]
allowed_paths:
  - src/aiplatform/tool_server/server.py
  - src/aiplatform/tool_server/__main__.py
  - tests/aiplatform/test_tool_server_vault_wiring.py
checks:
  - python -m pytest -q tests/aiplatform/test_tool_server_vault_wiring.py tests/aiplatform/test_tool_server_records.py tests/aiplatform/test_isolation_tool_server.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/tool_server tests/aiplatform/test_tool_server_vault_wiring.py
  - mypy src/aiplatform/tool_server
---
# Tool server: serve the notes.* tools through aivault

## Goal
Agents reach vault notes only through the tool server's `notes.*` tools (spec v2 7.1).
`VaultTools` (in `src/aiplatform/tool_server/vault_tools.py`) and `AivaultClient` (in
`src/aiplatform/aivault/client.py`) are written and merged. Wire them in, the same way
`RecordTools` is wired.

1. `ToolServer.__init__` in `server.py` takes a new keyword `vault: VaultTools | None = None`
   after `records`. Add an `Args:` line "vault: The vault note tools, when given (spec v2 7.1)."
   When it is given, `self.handlers.update(vault.handlers())`, right after the records line.
2. `tool_server/__main__.py`: new argument `--aivault-socket` (type Path, default
   `aiplatform.aivault.client.DEFAULT_SOCKET`). Pass
   `vault=VaultTools(AivaultClient(args.aivault_socket))` to `ToolServer(...)`.
   Don't change anything else in either file.

NEVER edit `tests/aiplatform/test_pivot_contracts.py`, `vault_tools.py` or `client.py`.

## Read only these
- `sed -n 100,200p src/aiplatform/tool_server/server.py`
- `sed -n 1,30p src/aiplatform/tool_server/__main__.py` and `sed -n 66,110p src/aiplatform/tool_server/__main__.py`
- `grep -n "class VaultTools" -A40 src/aiplatform/tool_server/vault_tools.py`
- `grep -n "DEFAULT_SOCKET\|class AivaultClient" src/aiplatform/aivault/client.py`
- `sed -n 1,60p tests/aiplatform/test_tool_server_records.py` (how records tests build a ToolServer)

## Tests (`tests/aiplatform/test_tool_server_vault_wiring.py`, about 6)
Use a fake client object with `read`, `list`, `search` and `draft` methods that record their
arguments, wrapped in a real `VaultTools`.
1. Without `vault`, `"notes.read" not in tools.handlers`.
2. With `vault`, all four names in `vault_tools.TOOLS` are in `tools.handlers`.
3. `tools.call(...)` of `notes.read` for an identity whose profile allows it reaches the fake
   client with the class and `rel` (build the identity like the records tests do; if no profile
   grants `notes.*` yet, put the tool in a test Policy and Identity `tools` the way the records
   tests do, or assert the call was refused by policy and that the handler is registered).
4. `main` passes `--aivault-socket` through: patch `ToolHttpServer`, `JsonLineServer`,
   `DockerClient`, `AuditClient` and `load_policy` in the module, run `main([...,
   "--aivault-socket", "/tmp/x.sock"])`, and check the ToolServer got a `VaultTools` whose
   client path is `Path("/tmp/x.sock")`.
