---
id: uc1a-read-and-save
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/aivault/changes.py
  - tests/aiplatform/test_uc1a_read_and_save.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc1a_read_and_save.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc1a_read_and_save.py
  - ruff format --check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc1a_read_and_save.py
  - mypy --follow-imports=silent src/aiplatform/aivault/changes.py
  - pydoclint src/aiplatform/aivault/changes.py
---
# Change journal: read a note and write a record

## Goal
In src/aiplatform/aivault/changes.py write the bodies of `read_note` and `save`, exactly as their docstrings say. Delete only their `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Leave everything else alone. Import with `from aiplatform.vault import layout, notes`.

How:
- `read_note`: `layout.open_note(root, cls, rel)`; `FileNotFoundError` gives None; `layout.VaultPathError` gives the fixed sentence. Read at most `notes.MAX_NOTE_BYTES + 1` bytes from the descriptor in a loop, close it in `finally`, and decode strict UTF-8.
- `save`: `folder = root / layout.SYSTEM / FOLDER`; `os.mkdir(folder, 0o700)`, where `FileExistsError` is fine; then open it with `os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW` and use that descriptor as `dir_fd` for every later call. Remove a leftover `.<id>.tmp` first. Create it with `os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW` and 0o600, write, `os.fsync`, then `os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)` and `os.fsync(fd)`. A text that can't be encoded gives the same sentence as an `OSError`.
- Put the JSON object in a private helper `_record(change: Change) -> dict[str, object]`.

## Tests
Create tests/aiplatform/test_uc1a_read_and_save.py. Build a vault in tmp_path with `_system` and the folders of `layout.SUBDIRS` for all three classes.
- `read_note`: a note with `\r\n` and `é` written with `write_bytes` comes back exactly; a missing note and a missing folder give None; `../x.md`, a symbolic link, a hard-linked note, one byte over the limit and bytes that are not UTF-8 raise the fixed sentence with `__cause__` None.
- `save`: the file read with `json.loads` is the exact expected object for a move (one edit with `before` None, one with `after` None). The folder has mode 0o700 and the file 0o600.
- Saving the same id with state `done` replaces it, and the folder holds just that one file.
- `os.fsync` or `os.replace` raising `OSError` (monkeypatch): the fixed sentence with `__cause__` None, no `.tmp` file, and an earlier record of that id is unchanged.
- `_system/changes` as a symbolic link to another folder: refused, and that folder stays empty.

## Read only these
- `sed -n 18,134p src/aiplatform/aivault/changes.py`
- `sed -n '/^def open_note/,/^    """/p' src/aiplatform/vault/layout.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names that are there stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path, id or text in an error message or a log unless a docstring says so. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
