---
id: af7-file-wiring
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 40
data_class: public
depends_on: [af6b-send-files, wl12-lookup-wiring]
allowed_paths:
  - src/aiplatform/pipeline_engine/standin.py
  - src/aiplatform/pipeline_engine/local.py
  - tests/aiplatform/test_af7_file_wiring.py
checks:
  - python -m pytest -q tests/aiplatform/test_af7_file_wiring.py tests/aiplatform/test_wl12_lookup_wiring.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_af7_file_wiring.py
  - ruff format --check src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_af7_file_wiring.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
  - pydoclint src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
---
# Files in chat: switch it on on the Mac

## Goal
1. standin.py: a last field on `StandInOptions`, `files: Callable[[WorkStore], LeadFiles] | None = None`, with the docstring "Reads files attached in chat; None offers none." In `assemble`, right after the `LeadLoop` is made: when it is set, `loop.files = opts.files(store)`.
2. local.py: `lead_files.READER_ROLE: Family.EXTRACT` joins the roles passed to the router. `build_local` passes `files=` a function that returns `LeadFiles(FileBox(store), router_ask(router, lead_files.READER_ROLE))`.

## Tests
Create tests/aiplatform/test_af7_file_wiring.py. tests/aiplatform/test_wl12_lookup_wiring.py shows how to build both engines.
- `build_standin` with `files` set: `chat.threads` has `attach`, and a turn with a text file ends with the scripted answer and the step `files.read`. Without it `attach` is None.
- What `build_local` passes: the router knows "file-reader" as EXTRACT, and `loop.files` uses the engine's own store.

## Read only these
- `sed -n '/^class StandInOptions/,/^LEAD_ROLES/p;/^def assemble/,/^    endpoints = /p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n 10,110p src/aiplatform/pipeline_engine/local.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
