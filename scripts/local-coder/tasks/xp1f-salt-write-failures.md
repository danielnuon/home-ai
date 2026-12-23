---
id: xp1f-salt-write-failures
kind: fix
risk: R2
priority: 2
steps: 50
minutes: 35
data_class: public
depends_on: [xp1e-private-ids-iterable]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1d_load_salt.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1d_load_salt.py tests/aiplatform/test_xp1a_private_ids.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1d_load_salt.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1d_load_salt.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: a failed key write leaves nothing behind

## Goal
In `load_salt` (scripts/local-coder/export_privacy.py), when writing or linking the new key fails, a `.export-salt.tmp.*` file stays in the queue folder, and it can hold a key. A short `os.write` also puts a short key in place for good, so every later export fails with "wrong size".
1. Write the key in a loop until all `SALT_BYTES` bytes are written (`os.write` returns how many it wrote).
2. Put everything from the `os.open` of the temporary file to the `os.link` in one `try`, with `tmp_path.unlink(missing_ok=True)` in its `finally`. `FileExistsError` from `os.link` is ignored; every other error is raised after the clean-up.
3. After that, both cases (just made, already there) use one single `os.open` + `_read_salt` block at the end of the function, instead of three copies. An `OSError` from that `os.open` is raised unchanged: today it is renamed "not a regular file" even when the cause is permissions.
Change nothing else: no docstring of `load_salt`, signature or constant, and no other function.

## Tests
Add to `TestLoadSalt` in tests/aiplatform/test_xp1d_load_salt.py, using `monkeypatch.setattr(os, ...)`:
- `os.write` raises `OSError(errno.ENOSPC, "full")`: `load_salt` raises OSError and `list(tmp_path.iterdir())` is empty.
- `os.link` raises the same error: same two assertions.
- `os.write` writes at most 10 bytes per call (wrap the real one): the key returned has 32 bytes and equals the file's bytes.
- `os.link` first creates the target with `b"R" * 32` and mode 0o600, then calls the real `os.link`: `load_salt` returns `b"R" * 32` and `.export-salt` is the only file left.
- A valid file with `os.getuid` patched to return the real uid + 1: raises OSError matching "wrong owner".

## Read only these
- `sed -n '/^def load_salt(/,/^def neutral_id(/p' scripts/local-coder/export_privacy.py`
- `sed -n 1,45p tests/aiplatform/test_xp1d_load_salt.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py. No network, no new packages, only made-up values.

## Done when
All checks pass.
