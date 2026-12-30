---
id: af6-file-ops
kind: feature
risk: R2
priority: 14
steps: 80
minutes: 40
data_class: public
depends_on: [af5-loop-files, sa3-later-ops]
allowed_paths:
  - src/aiplatform/pipeline_engine/endpoints.py
  - tests/aiplatform/test_af6_file_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_af6_file_ops.py tests/aiplatform/test_front_door.py tests/control_center/test_engine_chat.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_af6_file_ops.py
  - ruff format --check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_af6_file_ops.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/endpoints.py
  - pydoclint src/aiplatform/pipeline_engine/endpoints.py
---
# Files in chat: the operations Brain calls

## Goal
In src/aiplatform/pipeline_engine/endpoints.py, class `ChatEndpoints`. "The box" is `self.loop.files.box`; when `self.loop.files` is None, every request that names files is refused with "Files can't be attached here."
1. `handle` catches `FileRefusedError` and `FileBoxError` together with `EndpointError`.
2. Three operations for `"brain"`, next to `chat.send`:
   - `chat.file_add` takes `name` and `data` (base64 text). Text longer than `4 * (MAX_FILE_BYTES // 3 + 1)` is refused with `extract.TOO_BIG` before it is decoded; `base64.b64decode(data, validate=True)` that fails, with `extract.UNREADABLE`. Then `box.add(extract.extract(name, raw), raw)`. The answer is `{"file": <view>}`, where the view is `{"id", "name", "kind", "pages", "cut", "size"}`.
   - `chat.file_drop` takes `file`: `box.drop`, and `{}`.
   - `chat.file` takes the thread from `_lead_thread` and `file`: `box.data(file, thread["id"])`; None is refused with "That file isn't in this conversation." The answer is `{"file": <view>, "data": <base64 text>}`.
3. `chat.send` takes `files`, a list of texts, else "Attach the files again."; missing is none. `box.check` runs before a new chat is opened, so a refused message leaves no empty chat. They go into the `TurnRequest`. The text is still needed: with files and no text the refusal is "Write what you want to know about it."
4. `chat.edit` passes `files_from=original.id`.
5. `chat.later` refuses a message that has files with "A message with files can't be saved for after."
6. The turn view has the key `files`: the views of an Owner message's files, else []. `_branch_on_show` asks `box.of_turns` once for the whole branch, not once for each turn.
7. The answers of `chat.threads` and `chat.thread` have the key `attach`: `{"most": MAX_FILES, "bytes": MAX_FILE_BYTES, "endings": list(ENDINGS)}`, or None when files can't be attached. Brain offers "+" only when it is set.
Nothing of a file, its name included, goes to the audit log.

## Tests
Create tests/aiplatform/test_af6_file_ops.py. Drive `handle` as tests/aiplatform/test_front_door.py does, with `engine.loop.files` set as in tests/aiplatform/test_af5_loop_files.py.
- Add, send, view: the Owner's message has the file, a lead's reply has [], and `chat.file` gives the same bytes back.
- Refused in the exact words: bad base64, too long, a ".docx", 6 files, a file of another chat, an unsent one in `chat.file`, a file sent twice, `files` as a text, files without words. After a refused first message `chat.threads` is as before.
- `chat.file_drop`, then sending it is refused.
- An edited message keeps its files; a branch into a new chat has none.
- `chat.later` with files is refused and the reply being written goes on.
- With `engine.loop.files = None`: `attach` is None, a plain message works, and all three operations and a message with files are refused.
- Another caller's user ID gets "forbidden" for the three operations; another lead's thread is refused for `chat.file`.
- The audit events hold neither the name nor a word of the file.

## Read only these
- `sed -n '/        self._ops: dict/,/        }$/p;/    def handle/,/    def thread_view/p;/    def turn_view/,/    # Owner commands/p;/    def _thread(/,/    def _regenerate/p' src/aiplatform/pipeline_engine/endpoints.py`
- `grep -n -A30 'def _later(' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/^MAX_FILE_BYTES/,/^class Extracted/p' src/aiplatform/chat_files/extract.py`
- `sed -n '/^UID/,/^def discord/p' tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
