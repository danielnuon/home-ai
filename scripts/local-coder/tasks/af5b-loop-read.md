---
id: af5b-loop-read
kind: feature
risk: R2
priority: 14
steps: 70
minutes: 40
data_class: public
depends_on: [af5a-loop-submit, cs4-steps-as-they-run, ad5a-outside-mark]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - src/aiplatform/pipeline_engine/tools.py
  - tests/aiplatform/test_af5b_loop_read.py
checks:
  - python -m pytest -q tests/aiplatform/test_af5b_loop_read.py tests/aiplatform/test_front_door.py tests/aiplatform/test_cs4_steps_as_they_run.py tests/aiplatform/test_wl11_loop_lookup.py tests/aiplatform/test_ad5a_outside_mark.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_af5b_loop_read.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_af5b_loop_read.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/tools.py
---
# Files in chat: read them before the answer

## Goal
1. tools.py: add `"files.read"` to OUTSIDE_TOOLS. It names the engine's own reading; no tool has it.
2. lead_loop.py: a private method called once at the start of `_think`, before `offered` is made. Nothing happens when `self.files` is None or `box.of_turns` finds no files on `path = self.store.path(reply.thread_id, reply.parent_id)`. Else:
   - store a step of the reply as `_think` does for a tool call: tool `lead_files.STEP`, state "streaming", then `self._emit(reply.id)`;
   - remove from `prompt.tools` what isn't in `lead_files.AFTER_FILES`;
   - `found = self.files.read(path, stream.cancel.is_set)`. If that raises, `found = {"about": ABOUT, "files": [], "answers": [], "facts": [], "notes": [UNREAD]}`;
   - `json.dumps(found)` goes into the step ("done", or "stopped" after an error), then `_emit`; `(STEP, text)` into `prompt.tool_results` and `{}` into `prompt.tool_args`.

## Tests
Create tests/aiplatform/test_af5b_loop_read.py. Use the engine and a scripted model as tests/aiplatform/test_cs4_steps_as_they_run.py does, with `engine.loop.files = LeadFiles(FileBox(engine.store), ask)` and a made-up `ask`. Add a file with `box.add(Extracted("a.txt", "text", ("made-up words",), False), b"made-up words")`.
- The first prompt holds the fact from `ask` and not the file's own words; the reply has one step `files.read`, "done"; it is "streaming" while `ask` runs.
- A call to `work.propose_resolution` is "no such tool" and the chat stays open; the same for the next message without files. Another chat has all its tools and no step.
- `read` that raises: the prompt holds UNREAD and the tools are limited.

## Read only these
- `sed -n '/    def _think/,/    def _partial/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/^STEP/,/^LEFT_OUT/p' src/aiplatform/pipeline_engine/lead_files.py`
- `grep -n -A3 '^OUTSIDE_TOOLS' src/aiplatform/pipeline_engine/tools.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
