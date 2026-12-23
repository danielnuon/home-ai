---
id: xp1a-private-ids
kind: feature
risk: R2
priority: 4
steps: 90
minutes: 55
data_class: public
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1a_private_ids.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1a_private_ids.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1a_private_ids.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1a_private_ids.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: private jobs, the key and neutral ids

## Goal
Write the bodies of `is_private`, `private_ids`, `load_salt`, `neutral_id` and `export_id` in scripts/local-coder/export_privacy.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and the `# noqa: DOC502 ...` comment on `load_salt`. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Leave `_not_written` defined: the redaction functions still call it. Standard library only (`hashlib`, `hmac`, `os`, `secrets`, `stat`); put imports at the top. This handles private data: an independent reviewer reads every line.

`load_salt`: build the temporary name with `secrets.token_hex(8)`; close every descriptor in `finally`; remove the temporary file in `finally` too (`missing_ok`). Read the key with `os.read` in a loop until `SALT_BYTES` bytes or end of file. Every `OSError` you raise yourself says what is wrong ("not a regular file", "wrong owner", "readable by others", "wrong size") and never contains the key.

Create tests/aiplatform/test_xp1a_private_ids.py. Load the module the way tests/aiplatform/test_factory_contracts.py does (copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import export_privacy`). Made-up ids only. Tests:
- `is_private`: `{"data_class": "public"}` is not private; `{}`, `{"data_class": None}`, `"Public"`, `"internal"`, `"restricted"`, `"unknown"` are private; `{"data_class": "public", "was_private": True}` is private.
- `private_ids`: a public task depending on a restricted one is private; a chain public -> public -> restricted makes both public tasks private; a public task depending on an id with no record is private; an unrelated public task is not; a cycle between two public tasks terminates and adds neither.
- `neutral_id("zq-1", b"k" * 32)` equals the documented hmac expression computed in the test, starts with `"private-"`, has 12 lowercase hex characters after it, is stable, and differs for another key or id.
- `export_id`: a known public id stays; a known private id and an unknown id both become their neutral ids.
- `load_salt(tmp_path)`: creates `.export-salt` with 32 bytes and mode 0o600 (`stat.S_IMODE`), returns the same bytes on a second call, and leaves no `.export-salt.tmp.*` file. Each of these raises OSError and its message does not contain the bytes: a 31-byte file; mode 0o644; a symlink to a valid 32-byte file; a directory; a FIFO (`os.mkfifo`; the call must return at once, so run it with a 5-second `signal.alarm` guard); a missing root.
- A pre-existing valid file (32 bytes, mode 600) is read, not replaced.

## Read only these
- `sed -n 1,140p scripts/local-coder/export_privacy.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
