---
id: cn2-chat-notes
kind: feature
risk: R2
priority: 6
steps: 80
minutes: 50
data_class: public
depends_on: [cn1-lead-notes]
gates: [done:vq1-search-op]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/pipeline_engine/standin.py
  - src/aiplatform/pipeline_engine/local.py
  - tests/aiplatform/test_cn2_chat_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_cn2_chat_notes.py tests/aiplatform/test_front_door.py tests/aiplatform/test_cn1_lead_notes.py
  - ruff check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_cn2_chat_notes.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_cn2_chat_notes.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
---
# Chat: Atlas can look things up in your notes

## Goal
Connect `LeadNotes` (src/aiplatform/pipeline_engine/lead_notes.py, already in your checkout) to chat. Only Atlas gets it: `PROFILES` gives `notes.*` to his profile P01 and to no other lead, and the tool server offers a `notes.` tool only when it has a handler.

1. tools.py: add `"notes.list"`, `"notes.read"` and `"notes.search"` to `LEAD_TOOLS`, and never `"notes.draft"`. The set's docstring says that file, Git, exec, web and other personal tools are absent and that notes are read-only. The module docstring's sentence about Phase 5 test data also says that Atlas reads public and internal notes through the vault service.
2. tools.py, `TOOL_SCHEMAS`:
   - `notes.list`: "What is due soon, overdue or waiting in the Owner's notes." No arguments.
   - `notes.search`: "Find the Owner's notes by words in them.", with `query`: "One or two words to look for."
   - `notes.read`: "Read one of the Owner's notes.", with `path`: "The path that notes.list or notes.search gave."
3. standin.py: a last field on `StandInOptions`, `notes: LeadNotes | None = None`, with a docstring under it: "Reads the vault for chat; None offers no note tools." In `assemble`, after `PlatformTools(store, status).register(tools)`: `if opts.notes is not None: tools.handlers.update(opts.notes.handlers())`.
4. local.py: a last field on `LocalOptions`, `vault_socket: Path = DEFAULT_SOCKET` (from `aiplatform.aivault.client`), listed under its `Attributes:` as "The vault service's socket, which chat reads notes through." `build_local` passes `notes=LeadNotes(opts.vault_socket)` in its `StandInOptions(...)`.

## Tests
Create tests/aiplatform/test_cn2_chat_notes.py.
Use `build_standin(StandInOptions(notes=...))` with a small subclass or fake of `LeadNotes` whose `handlers` answer made-up data.
- With notes given, `tools_for(identity_for(LEADS["atlas"], session, thread))` holds the three names and not `notes.draft`. For spark, foreman, custodian and wayfinder it holds no `notes.` name.
- Without notes, Atlas gets no `notes.` name.
- A scripted model (an object with `reply(self, prompt)`, passed as `words`) that first returns `ModelReply(tool="notes.search", args={"query": "roof"})` and then text: on the second call, `prompt.tool_results` holds the hit's title, the turn ends with the text, and the fake was asked once. Write it as tests/aiplatform/test_front_door.py does its scripted model.
- The same model asking for `notes.draft`: the result says there is no such tool, and the fake is never called.
- The `tool.call` audit event for `notes.search` has `args_masked == {}` and the query is nowhere in `repr(events)`.
- A handler that raises `VaultToolError("The notes can't be reached right now.")`: the turn still ends with the model's answer.
- Every name in `LEAD_TOOLS` has an entry in `TOOL_SCHEMAS`.

## Read only these
- `sed -n '1,75p' src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/^class StandInOptions/,/^LEAD_ROLES/p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^def assemble/,/^    loop = /p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^class LocalOptions/,/^def model_label/p' src/aiplatform/pipeline_engine/local.py`
- `grep -n 'store_opts = ' -A8 src/aiplatform/pipeline_engine/local.py`
- `sed -n 1,95p tests/aiplatform/test_front_door.py`
- `sed -n 185,235p tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
