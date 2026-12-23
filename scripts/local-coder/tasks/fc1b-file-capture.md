---
id: fc1b-file-capture
kind: feature
risk: R2
priority: 9
steps: 70
minutes: 45
data_class: public
depends_on: [fc1a-filed-text]
allowed_paths:
  - src/aiplatform/aivault/filing.py
  - tests/aiplatform/test_fc1b_file_capture.py
checks:
  - python -m pytest -q tests/aiplatform/test_fc1b_file_capture.py tests/aiplatform/test_fc1a_filed_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/filing.py tests/aiplatform/test_fc1b_file_capture.py
  - ruff format --check src/aiplatform/aivault/filing.py tests/aiplatform/test_fc1b_file_capture.py
  - mypy --follow-imports=silent src/aiplatform/aivault/filing.py
  - pydoclint src/aiplatform/aivault/filing.py
---
# Filing a capture: move the note safely

## Goal
In src/aiplatform/aivault/filing.py write the body of `file_capture`, exactly as its docstring says, and delete `_not_written`, which nothing uses after that. Use small private helpers so no function gets complex: one that reads a note's bytes through `layout.open_note`, one that writes the new note. Import with `from aiplatform.vault import layout, notes`.

## Tests
Create tests/aiplatform/test_fc1b_file_capture.py. Build a vault in tmp_path with the folders of `layout.SUBDIRS` for the internal class.
- A task goes to notes/, a project to projects/; the name stays, the capture is gone, the returned path is right and the content equals `filed_text(...)`.
- Refused with "Only a quick note can be filed.": `notes/x.md`, `captures/sub/x.md`, `captures/x.txt`, `../captures/x.md`, `captures/../notes/x.md`, `/captures/x.md`, a capture that is a symbolic link, a capture with two hard links, and any capture in the public class. Nothing changes on disk.
- A missing capture raises FileNotFoundError.
- A different note already at the target: refused, both files keep their bytes.
- The same bytes already at the target (a move that was cut off): the capture is removed and the path returned.
- `notes` being a symbolic link to another folder: refused or an OSError, and that folder stays empty.
- `os.fsync` raising OSError on its first call, and in a second case on its second call (monkeypatch): the new file is gone and the capture is still there.
- `os.unlink` raising OSError when it removes the capture: OSError comes out, both notes are there, and the same call again finishes the move.
- The capture changes between the two reads (monkeypatch the reading helper so the second call gives other bytes): refused with the "changed" sentence, the new file is gone, the capture is still there. When the target existed already with the same bytes, it is not removed.
- A capture that is not UTF-8 and one that is too large are refused with their sentences.

## Read only these
- `cat src/aiplatform/aivault/filing.py`
- `sed -n '/^def _walk/,$p' src/aiplatform/vault/layout.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
