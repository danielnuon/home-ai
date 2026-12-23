---
id: xp1d-load-salt
kind: feature
risk: R2
priority: 4
steps: 80
minutes: 45
data_class: public
replaces: [xp1a-private-ids]
depends_on: [xp1c-private-ids]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1d_load_salt.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1d_load_salt.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1d_load_salt.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1d_load_salt.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: the export key file

## Goal
Write the body of `load_salt` in scripts/local-coder/export_privacy.py, exactly as its docstring says. Delete only its `_ = ...` and `_not_written(...)` lines and the `# noqa: DOC502 ...` comment on it. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Leave `_not_written` defined: the redaction functions still call it. Standard library only (`os`, `secrets`, `stat`); put imports at the top. This handles private data: an independent reviewer reads every line.

Build the temporary name with `secrets.token_hex(8)`. Close every descriptor in `finally`, and remove the temporary file in `finally` too (`missing_ok`). Read the key with `os.read` in a loop until you have `SALT_BYTES` bytes or reach the end of the file. Every `OSError` you raise yourself says what is wrong ("not a regular file", "wrong owner", "readable by others", "wrong size") and never contains the key.

Create tests/aiplatform/test_xp1d_load_salt.py. Start it with the `sys`, `Path`, `LOCAL_CODER` and `sys.path.insert` lines from the top of tests/aiplatform/test_xp1a_private_ids.py, then `import export_privacy`. Tests, each with `tmp_path`:
- The first call creates `.export-salt` with 32 bytes and mode 0o600 (`stat.S_IMODE`). A second call returns the same bytes, and no `.export-salt.tmp.*` file is left.
- A valid file that is already there (32 bytes, mode 600) is read, not replaced.
- Each of these raises OSError, and the message does not contain the file's bytes: a 31-byte file; mode 0o644; a symlink to a valid 32-byte file; a directory; a FIFO (`os.mkfifo`; the call must return at once, so guard it with a 5-second `signal.alarm`); a missing root.

## Read only these
- `sed -n 19,32p scripts/local-coder/export_privacy.py`
- `sed -n 88,114p scripts/local-coder/export_privacy.py`
- `sed -n 1,8p tests/aiplatform/test_xp1a_private_ids.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
