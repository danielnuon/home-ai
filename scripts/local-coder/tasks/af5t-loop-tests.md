---
id: af5t-loop-tests
kind: test
risk: R1
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af5b-loop-read]
allowed_paths:
  - tests/aiplatform/test_af5t_loop_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_af5t_loop_edges.py
  - ruff check tests/aiplatform/test_af5t_loop_edges.py
  - ruff format --check tests/aiplatform/test_af5t_loop_edges.py
---
# Files in chat: branches, stops and marks

## Goal
Create tests/aiplatform/test_af5t_loop_edges.py. Change no other file.

## Tests
Use the engine and a scripted model as tests/aiplatform/test_cs4_steps_as_they_run.py does, with `engine.loop.files = LeadFiles(FileBox(engine.store), ask)` and a made-up `ask`. Add a file with `box.add(Extracted("a.txt", "text", ("made-up words",), False), b"made-up words")`.
- Regenerating a reply reads the files again, and the new reply has its own step.
- A message edited without `files_from` is a branch without files: all tools are back and there is no step.
- `halt` while `ask` runs: the reply ends as "stopped", and no tool of the lead ran.
- With made-up handlers that record `who.extra`: in a chat branched from this one (`parent_thread`), `who.extra["outside"]` is "chat".
- With a made-up handler for "web.lookup": it may still be called after the files, and after it only tools in `lead_web.AFTER_LOOKUP` work.

## Read only these
- `sed -n '/    def submit/,/    def run/p;/    def _think/,/    def _partial/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `cat tests/aiplatform/test_af5b_loop_read.py`

## Boundaries
Only the listed path. The code is right already, so every test passes as soon as it is written; if one can't, leave it out and say which. No network, no new packages, only made-up values.

## Done when
All checks pass.
