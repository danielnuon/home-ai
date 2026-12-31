---
id: af6b-send-files
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [af6a-file-ops]
allowed_paths:
  - src/aiplatform/pipeline_engine/endpoints.py
  - tests/aiplatform/test_af6b_send_files.py
checks:
  - python -m pytest -q tests/aiplatform/test_af6b_send_files.py tests/aiplatform/test_front_door.py tests/control_center/test_engine_chat.py
  - ruff check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_af6b_send_files.py
  - ruff format --check src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_af6b_send_files.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/endpoints.py
  - pydoclint src/aiplatform/pipeline_engine/endpoints.py
---
# Files in chat: send and show them

## Goal
In class `ChatEndpoints`:
1. `_send` takes `files`, a list of texts (else "Attach the files again."); missing is none. With files off: "Files can't be attached here." `box.check` runs before a new chat is opened. They go into the `TurnRequest`. Files without words: "Write what you want to know about it."
2. `_edit` passes `files_from=original.id` when `self.loop.files` is set and `original` has files.
3. `_later` refuses a message that has files with "A message with files can't be saved for after."
4. The turn view gets the key `files`: the `_file_view`s of an Owner message, else []. `_branch_on_show` asks `box.of_turns` once for the whole branch.
5. The answers of `_threads` and `_thread` get the key `attach`: `{"most": MAX_FILES, "bytes": MAX_FILE_BYTES, "endings": list(ENDINGS)}`, or None when files are off.

## Tests
Create tests/aiplatform/test_af6b_send_files.py. Drive `handle` as tests/aiplatform/test_front_door.py does, with `engine.loop.files` set as in tests/aiplatform/test_af5a_loop_submit.py.
- Send with a file: the Owner's message shows it, the reply shows [], and an edited message keeps it.
- Refused in the exact words: 6 files, a file sent twice, `files` as a text, no words. After a refused first message `chat.threads` is as before.
- `chat.later` with files is refused, and the reply being written goes on.
- Files off: `attach` is None and a plain message works.

## Read only these
- `sed -n '/    def turn_view/,/    # Owner commands/p;/    def _thread(/,/    def _regenerate/p' src/aiplatform/pipeline_engine/endpoints.py`
- `grep -A30 'def _later(\|def _file_view' src/aiplatform/pipeline_engine/endpoints.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
