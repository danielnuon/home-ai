---
id: ob1a-read-file
kind: feature
risk: R2
priority: 4
steps: 50
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob1a_read_file.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob1a_read_file.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob1a_read_file.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob1a_read_file.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: read one outbox file safely

## Goal
Add one private function to scripts/local-coder/outbox.py, above `read_checked`: `_read_text(path: Path) -> str`, with a docstring. Leave `read_checked`, `collect` and `_not_written` alone.
1. `os.open` with `os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK`. Everything after it is in `try`, with `os.close` in `finally`.
2. `os.fstat` on the descriptor. Raise ValueError "not a regular file" unless `stat.S_ISREG`, "has a second name" unless `st_nlink == 1`, and "too large" when `st_size > MAX_BYTES`.
3. Call `os.read` in a loop until it returns b"" or `MAX_BYTES + 1` bytes are read. More than `MAX_BYTES` bytes: ValueError "too large".
4. Decode strict UTF-8. A UnicodeDecodeError becomes ValueError "not UTF-8" `from None`.
An OSError is not caught.

## Tests
Create tests/aiplatform/test_ob1a_read_file.py. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`. Use tmp_path for files.
- "héllo\n" comes back unchanged. So do exactly MAX_BYTES bytes.
- MAX_BYTES + 1 bytes, a hard-linked file, a folder and a FIFO (`os.mkfifo`) raise ValueError. The FIFO doesn't hang.
- `os.fstat` patched to report `st_size` 1 for a file of MAX_BYTES + 1 bytes: "too large". The patch returns a `types.SimpleNamespace` with `st_mode`, `st_nlink` and `st_size`.
- `os.read` patched to return at most 3 bytes per call: the whole text comes back.
- A symbolic link and a missing file raise OSError.
- b"\xff": the error is a plain ValueError (`type(error) is ValueError`), its text is "not UTF-8", and `__suppress_context__` is True.
- `os.close` is called once when a check fails (wrap it and count).

## Read only these
- `sed -n '/^MAX_REQUEST_CHARS/,/^def read_checked/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
