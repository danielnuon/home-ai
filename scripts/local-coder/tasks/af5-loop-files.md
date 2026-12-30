---
id: af5-loop-files
kind: feature
risk: R2
priority: 14
steps: 80
minutes: 40
data_class: public
depends_on: [af4-lead-files, sa2-send-after, cs4-steps-as-they-run, ad5a-outside-mark]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - src/aiplatform/pipeline_engine/tools.py
  - tests/aiplatform/test_af5_loop_files.py
checks:
  - python -m pytest -q tests/aiplatform/test_af5_loop_files.py tests/aiplatform/test_front_door.py tests/aiplatform/test_cs4_steps_as_they_run.py tests/aiplatform/test_wl11_loop_lookup.py tests/aiplatform/test_ad5a_outside_mark.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_af5_loop_files.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_af5_loop_files.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py
---
# Files in chat: read them before the answer

## Goal
Change only what is listed.
1. tools.py: add `"files.read"` to `OUTSIDE_TOOLS`. It is the name of the engine's own reading, not of a tool.
2. lead_loop.py, `TurnRequest`: two last fields, `files: tuple[str, ...] = ()` and `files_from: str | None = None`, and in its docstring "``files`` are the ids of the files sent with ``text``; ``files_from`` is the message this one replaces, whose files it keeps."
3. `LeadLoop.__init__`: `self.files: LeadFiles | None = None`, with the comment "Set where the engine is put together; None when files can't be attached."
4. `submit`, for a new message (not `regenerate`): when `self.files` is None and `request.files` isn't empty, raise `FileBoxError(GONE)` before anything else. Otherwise hold `self.store.lock` from `self.files.box.check(request.files)`, which comes before the lead session and `halt`, until after the Owner's turn is stored and `box.attach(request.files, thread["id"], owner.id)` has run; with `files_from`, `box.carry(request.files_from, owner.id)` instead. A message without files changes nothing in how it runs today.
5. A new private `_read_files(self, session, reply, prompt, cancel)`, called once at the start of `_think`, before `offered` is made: with `self.files` set, `found = self.files.read(self.store.path(reply.thread_id, reply.parent_id), cancel.is_set)`. None: nothing happens. Otherwise the tools in `prompt.tools` that are not in `lead_files.AFTER_FILES` are removed, `json.dumps(found)` goes into `prompt.tool_results` under `lead_files.STEP` with `{}` in `prompt.tool_args`, and it is stored as a step of the reply. The step is there with state "streaming" while the files are read and "done" after, with `self._emit(reply.id)` each time, in the way `_think` does it for a tool call. It is shown only when a message on the path has files: ask `box.of_turns` first.
6. If `read` raises, the step ends as "stopped", the same tools are removed, and `{"about": ABOUT, "files": [], "answers": [], "facts": [], "notes": [UNREAD]}` goes into the prompt, so that the lead says it couldn't read them.

## Tests
Create tests/aiplatform/test_af5_loop_files.py. Use the engine and a scripted model as tests/aiplatform/test_cs4_steps_as_they_run.py does. Set `engine.loop.files = LeadFiles(FileBox(engine.store), ask)` with a made-up `ask`, and add files with `box.add(Extracted("a.txt", "text", ("made-up words",), False), b"made-up words")`.
- A message with a file: the first prompt the model sees holds the fact from `ask` and `files.read`, and not the file's own words; the reply has one step `files.read`, state "done".
- `prompt.tools` of that reply is within AFTER_FILES; a call to `work.propose_resolution` is "no such tool" and the thread stays open. The next message in the chat, without files, has the same limit and is read again. A message in another chat has all its tools and no step.
- Regenerating reads them again. A message edited with `files_from` has the files; a sibling branch without files has all its tools.
- While `ask` runs, the step's state is "streaming". `halt` during it: the reply ends as stopped and the lead's model isn't given the chance to act.
- `read` that raises: the prompt holds UNREAD, the tools are still limited, and the reply ends normally.
- `submit` with an unknown or already sent file raises FileBoxError; no turn was added, and a reply that was being written goes on. With `files` None on the loop and an id in the request: the same.
- Two `submit` calls at once with the same file: exactly one works.
- A chat branched from this one is marked as having read outside text (`who.extra["outside"]` is "chat").

## Read only these
- `sed -n '/^class TurnRequest/,/^class _Running/p;/    def submit/,/    def run/p;/    def _think/,/    def _partial/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/^STEP/,$p' src/aiplatform/pipeline_engine/lead_files.py`
- `sed -n '/^OUTSIDE_TOOLS/,/^"""/p' src/aiplatform/pipeline_engine/tools.py`
- `grep -n -A12 'def check\|def attach\|def carry\|def of_turns' src/aiplatform/pipeline_engine/file_box.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
