---
id: af4-lead-files
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 40
data_class: public
depends_on: [af2-read-files, af3-file-box]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_files.py
  - tests/aiplatform/test_af4_lead_files.py
checks:
  - python -m pytest -q tests/aiplatform/test_af4_lead_files.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/pipeline_engine/lead_files.py tests/aiplatform/test_af4_lead_files.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_files.py tests/aiplatform/test_af4_lead_files.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_files.py
  - pydoclint src/aiplatform/pipeline_engine/lead_files.py
---
# Files in chat: what a lead learns

## Goal
In src/aiplatform/pipeline_engine/lead_files.py write the body of `LeadFiles.read` exactly as its docstring says.
1. The Owner's turns are those of `path` with `author == "owner"`; `self.box.of_turns` gives their files. The sources are `read.Source(file.name, self.box.text(file.id))`.
2. `read.read_files(self.ask, question, sources, groups, stopped=stopped, clock=self.clock)`.
3. The answer is a plain dict of lists, strings and numbers, so that `json.dumps` takes it. A fact is `{"text", "file", "page"}`.

## Tests
Create tests/aiplatform/test_af4_lead_files.py. Use a real `FileBox` on an in-memory `WorkStore` and a made-up `ask` that answers JSON in the reader's form.
- No files anywhere on the path: None, and `ask` is never called.
- Files on the last message: the question is that message alone; 40 parts give FIRST_GROUPS calls. The next message without files: LATER_GROUPS calls, and the question holds the last two of the Owner's texts, not a lead's.
- Two messages with files: only the newer one's are read.
- A tool turn or a lead turn that somehow has a file is not looked at.
- The question is cut to its last MAX_QUESTION characters.
- `notes`: [] for a whole reading; [PART] when parts were left out, and when a file was cut; [UNREAD] when `ask` always raises; [PART, LEFT_OUT] or [LEFT_OUT] with a part that holds orders.
- `json.dumps` of the result holds the fact and the file's name, and not a word of the file that `ask` didn't repeat.
- `stopped` is passed on: True from the start gives no call.

## Read only these
- `cat src/aiplatform/pipeline_engine/lead_files.py`
- `sed -n '/^class FileBox:/,$p' src/aiplatform/pipeline_engine/file_box.py | grep -A3 "def "`
- `sed -n '/^class Source/,/^def parts_of/p' src/aiplatform/chat_files/read.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
