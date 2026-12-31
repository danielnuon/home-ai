---
id: af5a-loop-submit
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [af4-lead-files, sa2-send-after]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - tests/aiplatform/test_af5a_loop_submit.py
checks:
  - python -m pytest -q tests/aiplatform/test_af5a_loop_submit.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_af5a_loop_submit.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_af5a_loop_submit.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py
---
# Files in chat: send them with a message

## Goal
1. `TurnRequest`: two last fields, `files: tuple[str, ...] = ()` and `files_from: str | None = None`. Its docstring gains "``files`` are the ids of the files sent with ``text``; ``files_from`` is the message this one replaces, whose files it keeps."
2. `LeadLoop.__init__`: `self.files: LeadFiles | None = None`, with the comment "Set where the engine is put together; None when files can't be attached."
3. `submit`, only for a new message with `files` or `files_from`: `self.files` None raises `FileBoxError(GONE)` first of all. Else `self.store.lock` is held from `box.check(request.files)`, which comes before the session and `halt`, until the Owner's turn is stored and has its files: `box.attach(files, thread["id"], owner.id)`, or `box.carry(files_from, owner.id)`.

## Tests
Create tests/aiplatform/test_af5a_loop_submit.py. Use the engine and a scripted model as tests/aiplatform/test_cs4_steps_as_they_run.py does, with `engine.loop.files = LeadFiles(FileBox(engine.store), ask)` and a made-up `ask`. Add a file with `box.add(Extracted("a.txt", "text", ("made-up words",), False), b"made-up words")`.
- The Owner's turn has the file. A message with `files_from` has it too.
- An unknown or sent file, and an id while `loop.files` is None: FileBoxError, no turn added, and a reply being written goes on.
- Two threads submit the same file at once: exactly one works.
- A message without files works with `loop.files` None.

## Read only these
- `sed -n '/^class TurnRequest/,/^class _Running/p;/    def submit/,/    def run/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `grep -A9 'def check\|def attach\|def carry' src/aiplatform/pipeline_engine/file_box.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
