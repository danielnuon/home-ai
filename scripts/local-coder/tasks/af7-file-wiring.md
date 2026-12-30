---
id: af7-file-wiring
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 40
data_class: public
depends_on: [af6-file-ops, wl12-lookup-wiring]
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
1. standin.py: a last field on `StandInOptions`, `files: Callable[[WorkStore], LeadFiles] | None = None`, with a docstring under it: "Reads files attached in chat; None offers none." In `assemble`, right after the `LeadLoop` is made: when it is set, `loop.files = opts.files(store)`.
2. local.py: `lead_files.READER_ROLE: Family.EXTRACT` joins the roles passed to the router. `build_local` passes `files=` a function that returns `LeadFiles(FileBox(store), router_ask(router, lead_files.READER_ROLE))`.

## Tests
Create tests/aiplatform/test_af7_file_wiring.py. Look at tests/aiplatform/test_wl12_lookup_wiring.py for how it builds both engines.
- `build_standin` with `files` set: `chat.threads` has `attach`, and a whole turn with a text file ends with the scripted answer and the step `files.read`. Without it `attach` is None.
- What `build_local` passes: the router knows the role "file-reader" as EXTRACT, and `loop.files` is a `LeadFiles` on the engine's own store.
- The model call the reader makes has no tools.

## Read only these
- `sed -n '/^class StandInOptions/,/^LEAD_ROLES/p;/^def assemble/,/^    endpoints = /p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n 10,110p src/aiplatform/pipeline_engine/local.py`
- `sed -n '/^STEP/,/^AFTER_FILES/p;/^class LeadFiles/,/    def read/p' src/aiplatform/pipeline_engine/lead_files.py`
- `sed -n '/^def router_ask/,/^    def ask/p' src/aiplatform/jobs/idea_ask.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
