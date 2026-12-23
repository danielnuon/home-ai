---
id: fc1c-filing-edits
kind: feature
risk: R2
priority: 9
steps: 50
minutes: 35
data_class: public
replaces: fc1b-file-capture
gates: [done:fc1a-filed-text, done:uc3-undo-change]
allowed_paths:
  - src/aiplatform/aivault/filing.py
  - tests/aiplatform/test_fc1c_filing_edits.py
checks:
  - python -m pytest -q tests/aiplatform/test_fc1c_filing_edits.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/filing.py tests/aiplatform/test_fc1c_filing_edits.py
  - ruff format --check src/aiplatform/aivault/filing.py tests/aiplatform/test_fc1c_filing_edits.py
  - mypy --follow-imports=silent src/aiplatform/aivault/filing.py
  - pydoclint src/aiplatform/aivault/filing.py
---
# Filing a capture: plan the move

## Goal
In src/aiplatform/aivault/filing.py write the body of `filing_edits`, exactly as its docstring says. Delete only its `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. If nothing uses `_not_written` after that, delete it and its import. The function writes nothing: `changes.commit` makes the edits. Import with `from aiplatform.aivault import changes` and `from aiplatform.vault import layout`; the `Edit` import that is there stays.

## Tests
Create tests/aiplatform/test_fc1c_filing_edits.py. Build a vault in tmp_path with `_system` and the folders of `layout.SUBDIRS` for all three classes.
- A task goes to `notes/`, a project to `projects/`; the name stays, the first edit's `after` equals `filed_text(...)`, the second edit's `before` is the capture's exact text. Nothing on disk changes.
- Passing the result to `changes.commit` moves the note; `changes.undo` puts the capture back byte for byte. A different note already at the target: ChangeConflictError and both files keep their bytes.
- "Only a quick note can be filed.": `notes/x.md`, `captures/sub/x.md`, `captures/x.txt`, `../captures/x.md`, `captures/../notes/x.md`, `/captures/x.md`, and any capture in the public class.
- "That note can't be read.": a symbolic link, a hard-linked note, bytes that are not UTF-8, a note over the limit. No message holds the path.
- A missing capture raises FileNotFoundError.

## Read only these
- `cat src/aiplatform/aivault/filing.py`
- `sed -n '/^def read_note/,/^def save/p' src/aiplatform/aivault/changes.py`
- `sed -n '/^def commit/,/^    Args:/p' src/aiplatform/aivault/changes.py`
- `sed -n '/^def parts/,/^def class_dir/p' src/aiplatform/vault/layout.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
