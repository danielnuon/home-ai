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
Write the body of `LeadFiles.read` exactly as its docstring says. The Owner's turns are those of `path` with `author == "owner"`; `self.box.of_turns` gives their files; a source is `Source(file.name, self.box.text(file.id))`. Call `read_files(self.ask, question, sources, groups, stopped=stopped, clock=self.clock)`. The answer holds only dicts, lists, strings and numbers.

## Tests
Create tests/aiplatform/test_af4_lead_files.py. Use a real `FileBox` on an in-memory `WorkStore` and a made-up `ask` that answers JSON in the reader's form.
- No files on the path: None, and no call.
- Files on the last message: the question is that message; 40 parts give FIRST_GROUPS calls. After a later message without files: LATER_GROUPS calls, and the question is the last two of the Owner's texts, not a lead's.
- With files on two messages only the newer one's are read. A file on a lead's or tool turn is not looked at.
- `notes`: [], [PART] for parts left out and for a cut file, [UNREAD] when `ask` raises, LEFT_OUT for a part with orders.
- `json.dumps` of the result holds the fact and no word that `ask` didn't repeat.

## Read only these
- `cat src/aiplatform/pipeline_engine/lead_files.py`
- `grep -A3 '    def ' src/aiplatform/pipeline_engine/file_box.py`
- `sed -n '/^class Source/,/^def _not/p' src/aiplatform/chat_files/read.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
